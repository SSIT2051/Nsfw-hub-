"""Static configuration: user agent, trackers, limits and output layout."""

from __future__ import annotations

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "data"
DEFAULT_STATE_DIR = PROJECT_ROOT / "state"
DEFAULT_CACHE_DIR = PROJECT_ROOT / "cache"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
)
CONTACT = "https://github.com/SSIT2051/Nsfw-hub-"

# Public trackers added to magnets that carry no tracker, or only one tracker.
# DHT is enabled by default in libtorrent, but trackers make peer discovery
# dependable for clients that keep DHT off or sit behind a restrictive NAT.
DEFAULT_TRACKERS = [
    "udp://tracker.opentrackr.org:1337/announce",
    "udp://open.stealth.si:80/announce",
    "udp://tracker.torrent.eu.org:451/announce",
    "udp://exodus.desync.com:6969/announce",
    "udp://tracker.openbittorrent.com:6969/announce",
    "udp://tracker.tiny-vps.com:6969/announce",
    "udp://tracker.dler.org:6969/announce",
    "https://tracker.tamersunion.org:443/announce",
]
# Magnets with fewer trackers than this get the default list appended.
MIN_TRACKERS = 6

# Network defaults. Every adapter may override these through its SourceSpec.
DEFAULT_TIMEOUT = 30
DEFAULT_RETRIES = 4
DEFAULT_RATE_LIMIT = 0.6       # seconds between requests to one host
DEFAULT_BUDGET = 400           # max HTTP requests per source per run
DEFAULT_MAX_PAGES = 4          # listing pages per source per run
DEFAULT_LIMIT = 0              # 0 = adapter default / no explicit cap
DEFAULT_WORKERS = 4

# A source may not shrink below this fraction of its previous feed unless the
# run is a full rebuild or --force is used. This is the guard that stops a
# broken layout or a temporary block from wiping a good feed.
MIN_SHRINK_RATIO = 0.70
MIN_FEED_ENTRIES = 1

# Direct-download hosts that Hydra's launcher maps to a built-in downloader
# (see getDownloadersForUri in hydralauncher/hydra). A source that publishes
# one of these can be exposed as a DDL exception instead of a magnet feed.
HYDRA_DDL_PREFIXES = (
    "https://gofile.io",
    "https://pixeldrain.com",
    "https://datanodes.to",
    "https://www.mediafire.com",
    "https://mediafire.com",
    "https://fuckingfast.co",
    "https://fuckingfast.net",
    "https://vikingfile.com",
    "https://vik1ngfile.site",
    "https://www.rootz.so",
    "https://rootz.so",
    "https://filekeeper.net/",
    "https://filekeeper.net",
    "https://1fichier.com",
)

# Files written under the output directory.
HUB_FEED = "hub.json"
HUB_LABELED_FEED = "hub-labeled.json"
CATALOG = "catalog.json"
DDL_FEED = "ddl.json"
DDL_LABELED_FEED = "ddl-labeled.json"
SOURCES_INDEX = "sources.json"
HEALTH = "health.json"
PER_SOURCE_DIR = "sources"
META_DIR = "meta"
