"""Registry of every torrent site in the hub, including mirrors and status.

``enabled`` means the site has a working adapter and passes the site's
robots.txt rules. Sites that are dead, private, JavaScript-only or
robots-blocked stay listed with the reason so the hub is honest about them.
"""

from __future__ import annotations

from .models import SourceSpec

SOURCES: tuple[SourceSpec, ...] = (
    SourceSpec(
        slug="apibay",
        name="The Pirate Bay",
        homepage="https://thepiratebay.org/",
        mirrors=[
            "https://thepiratebay.org/",
            "https://thepiratebay3.org/",
            "https://apibay.org/",
        ],
        kind="both",
        adapter="apibay",
        priority=100,
        rate_limit=0.6,
        max_pages=1,
        budget=300,
        notes="Uses the public APIBay JSON API (the official TPB search API). "
        "Queries the Games (400) and Porn (500) categories.",
    ),
    SourceSpec(
        slug="tokyotosho",
        name="Tokyo Toshokan",
        homepage="https://www.tokyotosho.info/",
        mirrors=[
            "https://www.tokyotosho.info/",
            "https://tokyotosho.se/",
            "https://tokyo-tosho.net/",
        ],
        kind="nsfw",
        adapter="tokyotosho",
        priority=90,
        rate_limit=1.0,
        max_pages=3,
        budget=200,
        notes="Hentai (Games) category. Magnets use base32 info-hashes; the "
        "builder converts them to 40-hex.",
    ),
    SourceSpec(
        slug="sukebei",
        name="Sukebei Nyaa",
        homepage="https://sukebei.nyaa.si/",
        mirrors=["https://sukebei.nyaa.si/"],
        kind="nsfw",
        adapter="sukebei",
        priority=85,
        rate_limit=5.0,
        max_pages=1,
        budget=120,
        notes="Adult games via RSS search. robots.txt disallows /download, so "
        "the builder uses the published info-hash instead of the .torrent URL.",
    ),
    SourceSpec(
        slug="nyaa",
        name="Nyaa Games",
        homepage="https://nyaa.si/",
        mirrors=["https://nyaa.si/"],
        kind="general",
        adapter="nyaa",
        priority=68,
        rate_limit=5.0,
        max_pages=1,
        budget=120,
        notes="SFW Software - Games category via RSS. The adapter uses the "
        "published info-hash and never touches /download.",
    ),
    SourceSpec(
        slug="limetorrents",
        name="LimeTorrents",
        homepage="https://www.limetorrents.fun/",
        mirrors=[
            "https://www.limetorrents.fun/",
            "https://www.limetorrents.info/",
            "https://www.limetorrents.zone/",
        ],
        kind="general",
        adapter="limetorrents",
        priority=80,
        rate_limit=1.0,
        max_pages=3,
        budget=200,
        notes="Games category. Listing rows link to detail pages that carry the "
        "full magnet.",
    ),
    SourceSpec(
        slug="fitgirl",
        name="FitGirl Repacks",
        homepage="https://fitgirl-repacks.site/",
        mirrors=["https://fitgirl-repacks.site/"],
        kind="general",
        adapter="fitgirl",
        priority=75,
        rate_limit=0.6,
        max_pages=4,
        budget=120,
        notes="WordPress REST API; magnets are embedded in the repack posts.",
    ),
    SourceSpec(
        slug="crotorrents",
        name="CroTorrents",
        homepage="https://crotorrents.com/",
        mirrors=["https://crotorrents.com/"],
        kind="general",
        adapter="crotorrents",
        priority=70,
        rate_limit=3.0,
        max_pages=3,
        budget=120,
        notes="WordPress REST API; magnets are embedded in the posts. "
        "robots.txt sets Crawl-delay: 3, which the client honours.",
    ),
    # ------------------------------------------------------------------
    # Listed but not enabled. The reason is part of the public catalogue.
    # ------------------------------------------------------------------
    SourceSpec(
        slug="torrentsgames",
        name="TorrentsGames",
        homepage="https://torrentsgames.net/",
        mirrors=["https://torrentsgames.net/", "https://ww38.torrentsgames.net/"],
        kind="general",
        adapter=None,
        enabled=False,
        notes="torrentsgames.net is parked. torrentsgames.org is an Indonesian "
        "SEO clone with no torrent or magnet links.",
    ),
    SourceSpec(
        slug="gazellegames",
        name="GazelleGames",
        homepage="https://gazellegames.net/",
        mirrors=["https://gazellegames.net/"],
        kind="general",
        adapter="gazellegames",
        enabled=False,
        requires_auth=True,
        auth_env="GAZELLEGAMES_COOKIE",
        notes="Private tracker. A logged-in cookie is required; the adapter is "
        "shipped but stays disabled until GAZELLEGAMES_COOKIE is provided.",
    ),
    SourceSpec(
        slug="downloadgamestorrents",
        name="Download Games Torrents",
        homepage="https://downloadgamestorrents.com/",
        mirrors=["https://downloadgamestorrents.com/"],
        kind="general",
        adapter=None,
        enabled=False,
        notes="Redirects to a parking/filter host; no public catalogue.",
    ),
    SourceSpec(
        slug="rarbg",
        name="RARBG",
        homepage="https://rarbg.to/",
        mirrors=["https://rarbg.to/", "https://rarbgmirror.com/"],
        kind="general",
        adapter=None,
        enabled=False,
        notes="RARBG shut down in 2023; the remaining domains are parked or "
        "clones.",
    ),
    SourceSpec(
        slug="torrentsbees",
        name="TorrentsBees",
        homepage="https://www.torrentsbees.com/",
        mirrors=["https://www.torrentsbees.com/", "https://ww17.torrentsbees.com/"],
        kind="general",
        adapter=None,
        enabled=False,
        notes="All known domains (com/net/to/org) fail DNS.",
    ),
    SourceSpec(
        slug="torrentsnack",
        name="TorrentSnack Games",
        homepage="https://games.torrentsnack.com/",
        mirrors=["https://games.torrentsnack.com/"],
        kind="general",
        adapter=None,
        enabled=False,
        notes="Certificate failure; the domain is effectively dead.",
    ),
    SourceSpec(
        slug="fapforfun",
        name="FapForFun",
        homepage="https://fapforfun.net/",
        mirrors=["https://fapforfun.net/"],
        kind="nsfw",
        adapter=None,
        enabled=False,
        notes="4,281 H-game posts, but downloads go through ouo.io/exe.io "
        "human-check shorteners. GGBases republishes FapForFun magnets, so its "
        "games are covered there.",
    ),
    SourceSpec(
        slug="anidex",
        name="AniDex",
        homepage="https://anidex.info/",
        mirrors=["https://anidex.info/"],
        kind="nsfw",
        adapter=None,
        enabled=False,
        notes="anidex.info and anidex.moe are unreachable from the build "
        "environment.",
    ),
    SourceSpec(
        slug="ggbases",
        name="GGBases",
        homepage="https://www.ggbases.com/",
        mirrors=["https://www.ggbases.com/", "https://ggb.dlgal.com/"],
        kind="nsfw",
        adapter="ggbases",
        enabled=True,
        robots_blocked=True,
        robots_override=True,
        permission_note="The site owner granted permission to use /magnet.so and "
        "/down.so (user-confirmed 2026-12-02).",
        priority=82,
        rate_limit=1.0,
        max_pages=1,
        budget=300,
        notes="Owner-permitted robots override. Magnets are resolved through "
        "view.so -> magnet.so -> the JSON hash endpoint on ggb.dlgal.com. "
        "Publishes FapForFun and girlcelly releases.",
    ),

    SourceSpec(
        slug="ptorrents",
        name="PTorrents",
        homepage="https://www.ptorrents.com/",
        mirrors=["https://www.ptorrents.com/"],
        kind="nsfw",
        adapter="ptorrents",
        enabled=True,
        priority=76,
        rate_limit=0.8,
        max_pages=2,
        budget=150,
        notes="Adult game category. The direct .torrent behind /dl.php is "
        "fetched and converted to a magnet.",
    ),
    SourceSpec(
        slug="torrents2download",
        name="Torrents2Download",
        homepage="https://torrents2download.com/",
        mirrors=["https://torrents2download.com/"],
        kind="general",
        adapter=None,
        enabled=False,
        notes="HTTP 503 maintenance page (host24hrs.com).",
    ),
    SourceSpec(
        slug="pcgamestorrents",
        name="PCGamesTorrents",
        homepage="https://pcgamestorrents.com/",
        mirrors=["https://pcgamestorrents.com/"],
        kind="general",
        adapter="pcgamestorrents",
        enabled=True,
        requires_browser=True,
        priority=72,
        rate_limit=1.0,
        max_pages=2,
        budget=120,
        notes="WordPress REST lists the posts; the magnet sits behind a "
        "JavaScript url-generator.php. A headless Chromium (Playwright) resolves "
        "the download button. Requires playwright; its Chromium is auto-detected.",
    ),
    SourceSpec(
        slug="1337x",
        name="1337x",
        homepage="https://1337x.pro/",
        mirrors=[
            "https://1337x.pro/",
            "https://1337x.to/",
            "https://1337x.st/",
            "https://x1337x.ws/",
        ],
        kind="general",
        adapter="1337x",
        enabled=True,
        priority=88,
        rate_limit=0.8,
        max_pages=1,
        budget=300,
        notes="The official domains answer with a Cloudflare challenge. The "
        "adapter uses the working 1337x.pro mirror, which allows / in "
        "robots.txt, supports POST search and exposes the real Info Hash on "
        "detail pages.",
    ),
    SourceSpec(
        slug="xxxadulttorrent",
        name="xXxAdultTorrent",
        homepage="https://xxxadulttorrent.org/",
        mirrors=["https://xxxadulttorrent.org/"],
        kind="nsfw",
        adapter=None,
        enabled=False,
        notes="Certificate failure and no working mirror. PTorrents now covers "
        "the adult-game gap.",
    ),
    SourceSpec(
        slug="igg",
        name="IGG Games",
        homepage="https://igg-games.com/",
        mirrors=["https://igg-games.com/"],
        kind="general",
        adapter="igg",
        enabled=True,
        requires_browser=True,
        ddl=True,
        priority=65,
        rate_limit=1.0,
        max_pages=1,
        budget=200,
        notes="WordPress game posts with bluemediafiles generators. A headless "
        "Chromium resolves GoFile/1Fichier links, which are emitted in the "
        "separate DDL feed because they are not magnets.",
    ),
    SourceSpec(
        slug="gamestorrents",
        name="Games Torrents",
        homepage="https://www.gamestorrents.tv/",
        mirrors=["https://www.gamestorrents.tv/", "https://www.gamestorrents.app/"],
        kind="general",
        adapter=None,
        enabled=False,
        notes="gamestorrents.app is now a server-rendered catalogue, but every "
        "download goes through /en/download/<hash>/ with a Cloudflare Turnstile "
        "challenge before it returns the .torrent. The catalogue is readable; "
        "the download gate is not bypassed.",
    ),
)

SOURCE_BY_SLUG = {source.slug: source for source in SOURCES}


def get_source(slug: str) -> SourceSpec:
    try:
        return SOURCE_BY_SLUG[slug]
    except KeyError as exc:
        raise KeyError(f"unknown source: {slug}") from exc


def enabled_sources() -> list[SourceSpec]:
    return [source for source in SOURCES if source.enabled and source.adapter]


def source_labels() -> dict[str, str]:
    return {source.slug: source.name for source in SOURCES}
