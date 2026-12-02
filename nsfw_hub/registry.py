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
        notes="The domain 302-redirects to a parking/mirror host that timed out "
        "from the build environment; no verified feed was possible.",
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
        notes="Returns HTTP 401 to non-browser clients; no public listing.",
    ),
    SourceSpec(
        slug="rarbg",
        name="RARBG",
        homepage="https://rarbg.to/",
        mirrors=["https://rarbg.to/", "https://rarbgmirror.com/"],
        kind="general",
        adapter=None,
        enabled=False,
        notes="RARBG shut down in 2023; the remaining domains are parked or clones.",
    ),
    SourceSpec(
        slug="torrentsbees",
        name="TorrentsBees",
        homepage="https://www.torrentsbees.com/",
        mirrors=["https://www.torrentsbees.com/", "https://ww17.torrentsbees.com/"],
        kind="general",
        adapter=None,
        enabled=False,
        notes="Parking redirect; timed out from the build environment.",
    ),
    SourceSpec(
        slug="torrentsnack",
        name="TorrentSnack Games",
        homepage="https://games.torrentsnack.com/",
        mirrors=["https://games.torrentsnack.com/"],
        kind="general",
        adapter=None,
        enabled=False,
        notes="Domain does not resolve (HTTP 000).",
    ),
    SourceSpec(
        slug="fapforfun",
        name="FapForFun",
        homepage="https://fapforfun.net/",
        mirrors=["https://fapforfun.net/"],
        kind="nsfw",
        adapter=None,
        enabled=False,
        notes="Publishes direct DDL (Pixeldrain), not torrents; excluded from a "
        "magnet-only hub.",
    ),
    SourceSpec(
        slug="anidex",
        name="AniDex",
        homepage="https://anidex.info/",
        mirrors=["https://anidex.info/"],
        kind="nsfw",
        adapter=None,
        enabled=False,
        notes="No response from the build environment (HTTP 000).",
    ),
    SourceSpec(
        slug="ggbases",
        name="GGBases",
        homepage="https://www.ggbases.com/",
        mirrors=["https://www.ggbases.com/", "https://ggb.dlgal.com/"],
        kind="nsfw",
        adapter=None,
        enabled=False,
        robots_blocked=True,
        notes="robots.txt disallows /magnet.so and /down.so, so magnets cannot be "
        "resolved without violating the site's rules.",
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
        adapter=None,
        enabled=False,
        notes="The torrent button points at an obfuscated url-generator.php page "
        "that did not expose a magnet or .torrent to the builder.",
    ),
    SourceSpec(
        slug="1337x",
        name="1337x",
        homepage="https://1337x.to/",
        mirrors=["https://1337x.to/", "https://1337x.st/", "https://x1337x.ws/"],
        kind="general",
        adapter=None,
        enabled=False,
        notes="Cloudflare 403 to non-browser clients; a browser/proxy transport "
        "would be required.",
    ),
    SourceSpec(
        slug="xxxadulttorrent",
        name="xXxAdultTorrent",
        homepage="https://xxxadulttorrent.org/",
        mirrors=["https://xxxadulttorrent.org/"],
        kind="nsfw",
        adapter=None,
        enabled=False,
        notes="No response from the build environment (HTTP 000).",
    ),
    SourceSpec(
        slug="igg",
        name="IGG Games",
        homepage="https://igg-games.com/",
        mirrors=["https://igg-games.com/"],
        kind="general",
        adapter=None,
        enabled=False,
        notes="Publishes direct DDL links, not magnets; excluded from a "
        "magnet-only hub.",
    ),
    SourceSpec(
        slug="gamestorrents",
        name="Games Torrents",
        homepage="https://www.gamestorrents.tv/",
        mirrors=["https://www.gamestorrents.tv/", "https://www.gamestorrents.app/"],
        kind="general",
        adapter=None,
        enabled=False,
        notes="Front end is a JavaScript SPA with no server-rendered magnet or "
        ".torrent links.",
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
