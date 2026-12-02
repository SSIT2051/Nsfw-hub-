"""Polite HTTP client: robots.txt, rate limits, retries and a request budget."""

from __future__ import annotations

import gzip
import http.cookiejar
import json
import random
import subprocess
import sys
import threading
import time
import zlib
from dataclasses import dataclass, field
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPCookieProcessor, Request, build_opener
from urllib.robotparser import RobotFileParser

from .config import DEFAULT_RETRIES, DEFAULT_TIMEOUT, USER_AGENT


class FetchError(RuntimeError):
    """A request failed after all retries."""


class BudgetExceeded(RuntimeError):
    """The per-source request budget was reached."""


class RobotsDisallowed(RuntimeError):
    """robots.txt forbids this URL."""


def log(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


@dataclass
class Response:
    status: int
    url: str
    content: bytes
    headers: dict[str, str] = field(default_factory=dict)

    @property
    def text(self) -> str:
        return self.content.decode("utf-8", "ignore")

    def json(self) -> Any:
        return json.loads(self.text)


class HttpClient:
    def __init__(
        self,
        *,
        user_agent: str = USER_AGENT,
        timeout: int = DEFAULT_TIMEOUT,
        retries: int = DEFAULT_RETRIES,
        rate_limit: float = 0.6,
        budget: int = 400,
        transport: str = "urllib",
        respect_robots: bool = True,
        robots_override: bool = False,
        verbose: bool = False,
    ) -> None:
        self.user_agent = user_agent
        self.timeout = timeout
        self.retries = retries
        self.rate_limit = max(0.0, rate_limit)
        self.budget = budget
        self.transport = transport
        self.respect_robots = respect_robots
        # Explicit, per-source opt-in for a site whose owner has granted
        # permission (recorded in the registry's permission_note).
        self.robots_override = robots_override
        self.verbose = verbose
        self._cookies = http.cookiejar.CookieJar()
        self._opener = build_opener(HTTPCookieProcessor(self._cookies))

        self.requests = 0
        self._lock = threading.Lock()
        self._host_locks: dict[str, threading.Lock] = {}
        self._last_request: dict[str, float] = {}
        self._robots: dict[str, RobotFileParser | None] = {}
        self._robots_disallow_all: set[str] = set()

    # -- public API --------------------------------------------------------

    def get(
        self,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        timeout: int | None = None,
        retries: int | None = None,
        transport: str | None = None,
        check_robots: bool = True,
        cookie: str | None = None,
    ) -> Response:
        return self._request(
            "GET",
            url,
            headers=headers,
            timeout=timeout,
            retries=retries,
            transport=transport,
            check_robots=check_robots,
            cookie=cookie,
        )

    def get_json(self, url: str, **kwargs: Any) -> Any:
        response = self.get(url, **kwargs)
        return response.json()

    def get_bytes(self, url: str, **kwargs: Any) -> bytes:
        return self.get(url, **kwargs).content

    def post_form(
        self,
        url: str,
        form: dict[str, Any] | None = None,
        *,
        headers: dict[str, str] | None = None,
        timeout: int | None = None,
        retries: int | None = None,
        transport: str | None = None,
        check_robots: bool = True,
        cookie: str | None = None,
    ) -> Response:
        body = urlencode(form or {}).encode("utf-8")
        merged = {"Content-Type": "application/x-www-form-urlencoded", **(headers or {})}
        return self._request(
            "POST",
            url,
            data=body,
            headers=merged,
            timeout=timeout,
            retries=retries,
            transport=transport,
            check_robots=check_robots,
            cookie=cookie,
        )

    def post_json(
        self,
        url: str,
        payload: dict[str, Any],
        *,
        headers: dict[str, str] | None = None,
        timeout: int | None = None,
        retries: int | None = None,
        transport: str | None = None,
        check_robots: bool = True,
        cookie: str | None = None,
    ) -> Any:
        body = json.dumps(payload).encode("utf-8")
        merged = {"Content-Type": "application/json", **(headers or {})}
        response = self._request(
            "POST",
            url,
            data=body,
            headers=merged,
            timeout=timeout,
            retries=retries,
            transport=transport,
            check_robots=check_robots,
            cookie=cookie,
        )
        return response.json()

    def can_fetch(self, url: str) -> bool:
        if not self.respect_robots or self.robots_override:
            return True
        origin = _origin(url)
        if origin in self._robots_disallow_all:
            return False
        parser = self._robots_for(origin)
        if parser is None:
            return True
        return parser.can_fetch(self.user_agent, url)

    # -- internals ---------------------------------------------------------

    def _request(
        self,
        method: str,
        url: str,
        *,
        data: bytes | None = None,
        headers: dict[str, str] | None = None,
        timeout: int | None = None,
        retries: int | None = None,
        transport: str | None = None,
        check_robots: bool = True,
        cookie: str | None = None,
    ) -> Response:
        if check_robots and not self.can_fetch(url):
            raise RobotsDisallowed(f"robots.txt disallows {url}")

        attempts = retries if retries is not None else self.retries
        transport = transport or self.transport
        last_error: Exception | None = None

        for attempt in range(attempts):
            self._take_budget()
            self._throttle(url)
            try:
                if transport == "curl":
                    response = self._curl(method, url, data, headers, timeout, cookie)
                else:
                    response = self._urllib(method, url, data, headers, timeout, cookie)
                if response.status >= 400:
                    raise HTTPError(url, response.status, f"HTTP {response.status}", response.headers, None)
                return response
            except BudgetExceeded:
                raise
            except HTTPError as error:
                last_error = error
                # 401/403/404 are not transient; retrying just wastes the budget
                # (Cloudflare 403s and missing pages are the common cases).
                if error.code in (401, 403, 404) or attempt + 1 >= attempts:
                    break
                time.sleep(self._retry_delay(error.code, attempt, error.headers))
            except (URLError, TimeoutError, OSError, FetchError) as error:
                last_error = error
                if attempt + 1 >= attempts:
                    break
                time.sleep(min(5.0 * (attempt + 1) + random.random(), 60.0))

        raise FetchError(f"{method} {url} failed: {last_error}")

    def _take_budget(self) -> None:
        with self._lock:
            if self.requests >= self.budget:
                raise BudgetExceeded(f"request budget of {self.budget} reached")
            self.requests += 1

    def _throttle(self, url: str) -> None:
        host = _host(url)
        lock = self._host_locks.setdefault(host, threading.Lock())
        with lock:
            interval = self.rate_limit
            if self.respect_robots and not self.robots_override:
                parser = self._robots_for(_origin(url))
                if parser is not None:
                    try:
                        delay = parser.crawl_delay(self.user_agent)
                    except Exception:
                        delay = None
                    if delay:
                        interval = max(interval, float(delay))
            last = self._last_request.get(host, 0.0)
            wait = max(0.0, last + interval - time.monotonic())
            if wait:
                time.sleep(wait)
            self._last_request[host] = time.monotonic()

    def _robots_for(self, origin: str) -> RobotFileParser | None:
        if origin in self._robots:
            return self._robots[origin]
        if origin in self._robots_disallow_all:
            return None

        parser: RobotFileParser | None = None
        robots_url = origin.rstrip("/") + "/robots.txt"
        try:
            response = self._raw_get(robots_url)
            if response.status in (401, 403):
                self._robots_disallow_all.add(origin)
                self._robots[origin] = None
                return None
            if response.status == 404:
                parser = None
            elif response.status < 400:
                parser = RobotFileParser()
                parser.parse(response.text.splitlines())
        except Exception:
            # A robots.txt that cannot be read does not block the source.
            parser = None

        self._robots[origin] = parser
        return parser

    def _raw_get(self, url: str) -> Response:
        """Fetch robots.txt without the robots check and without counting twice."""
        with self._lock:
            self.requests += 1
        return self._urllib("GET", url, None, None, self.timeout, None)

    def _urllib(
        self,
        method: str,
        url: str,
        data: bytes | None,
        headers: dict[str, str] | None,
        timeout: int | None,
        cookie: str | None,
    ) -> Response:
        merged = {
            "User-Agent": self.user_agent,
            "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Accept-Encoding": "identity",
        }
        merged.update(headers or {})
        if cookie:
            merged["Cookie"] = cookie

        request = Request(url, data=data, headers=merged, method=method)
        try:
            with self._opener.open(request, timeout=timeout or self.timeout) as response:
                raw = response.read()
                encoding = (response.headers.get("Content-Encoding") or "").lower()
                if encoding == "gzip":
                    raw = gzip.decompress(raw)
                elif encoding == "deflate":
                    raw = zlib.decompress(raw)
                return Response(
                    status=response.status,
                    url=response.geturl(),
                    content=raw,
                    headers=dict(response.headers.items()),
                )
        except HTTPError as error:
            body = b""
            try:
                body = error.read()
            except Exception:
                pass
            return Response(
                status=error.code,
                url=url,
                content=body,
                headers=dict(error.headers.items()) if error.headers else {},
            )

    def _curl(
        self,
        method: str,
        url: str,
        data: bytes | None,
        headers: dict[str, str] | None,
        timeout: int | None,
        cookie: str | None,
    ) -> Response:
        command = [
            "curl",
            "-sS",
            "-L",
            "--max-time",
            str(timeout or self.timeout),
            "-A",
            self.user_agent,
            "-H",
            "Accept: text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
            "-w",
            "\n%{http_code}",
        ]
        if method == "POST":
            command += ["-X", "POST"]
        if data is not None:
            command += ["--data-binary", "@-"]
        if cookie:
            command += ["-H", f"Cookie: {cookie}"]
        for key, value in (headers or {}).items():
            command += ["-H", f"{key}: {value}"]
        command.append(url)

        completed = subprocess.run(
            command,
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=(timeout or self.timeout) + 10,
        )
        if completed.returncode != 0:
            raise FetchError(completed.stderr.decode("utf-8", "ignore").strip() or "curl failed")
        raw = completed.stdout
        newline = raw.rfind(b"\n")
        if newline < 0:
            raise FetchError("curl returned no status")
        status_text = raw[newline + 1 :].strip()
        body = raw[:newline]
        try:
            status = int(status_text)
        except ValueError as exc:
            raise FetchError(f"curl returned an invalid status: {status_text!r}") from exc
        return Response(status=status, url=url, content=body, headers={})

    @staticmethod
    def _retry_delay(code: int, attempt: int, headers: Any) -> float:
        retry_after = ""
        if headers:
            try:
                retry_after = (headers.get("Retry-After") or "").strip()
            except Exception:
                retry_after = ""
        if code == 429:
            if retry_after.isdigit():
                return min(float(retry_after), 120.0)
            return min(30.0 * (attempt + 1), 120.0)
        if code in (403, 503):
            return min(15.0 * (attempt + 1), 120.0)
        return min(2.0 * (attempt + 1) + random.random(), 30.0)


def _host(url: str) -> str:
    return urlsplit(url).netloc.lower()


def _origin(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}".lower()
