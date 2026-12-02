"""GazelleGames adapter (private tracker).

GazelleGames requires a logged-in session. The adapter is intentionally a
guarded stub: it stays disabled in the registry until ``GAZELLEGAMES_COOKIE``
is supplied, so the build never pretends to have data it cannot fetch.
"""

from __future__ import annotations

import os

from ..models import TorrentItem
from .base import BaseAdapter, FetchContext


class GazelleGamesAdapter(BaseAdapter):
    slug = "gazellegames"

    def fetch(self, ctx: FetchContext) -> list[TorrentItem]:
        cookie = os.environ.get("GAZELLEGAMES_COOKIE", "").strip()
        if not cookie:
            raise RuntimeError(
                "GazelleGames is a private tracker: set GAZELLEGAMES_COOKIE to a "
                "logged-in session cookie to enable it"
            )
        # The site's Gazelle API is session-gated. Keeping this explicit makes
        # it clear that no unauthenticated scraping is attempted.
        raise NotImplementedError(
            "GazelleGames API support needs a verified session; provide "
            "GAZELLEGAMES_COOKIE and the API shape can be wired in"
        )
