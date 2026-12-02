# NSFW Torrent Hub — a Hydra Launcher torrent source hub

A reproducible builder for [Hydra Launcher](https://hydralauncher.gg/) download
sources that index game torrents from several public trackers. It normalises
torrent results into valid `magnet:` URIs, writes one strict Hydra feed per
site, and also writes a combined hub feed.

The important Hydra detail: **Hydra only enables its torrent downloader for URIs
that start with `magnet:`** (`getDownloadersForUri` in the launcher). A plain
`.torrent` URL produces no downloader. The torrent feeds therefore convert every
result to a magnet, including `.torrent`-only sources (bencode decode → SHA-1 of
the raw `info` dictionary) and sources that publish 32-character base32
info-hashes. IGG publishes direct-download links instead, so it is written to a
separate `data/ddl.json` feed whose `uris` use Hydra-supported DDL hosts.

PCGamesTorrents and IGG need the optional Playwright browser (see Usage). Every
other adapter uses the Python standard library.

## What you get

| File | Purpose |
| --- | --- |
| `data/hub.json` | Combined feed: every torrent, de-duplicated by info-hash. Add this to Hydra for everything. |
| `data/sources/<site>.json` | One feed per site. Add only the sites you want; this is the source-selection mechanism. |
| `data/hub-labeled.json` | Combined feed with `[Site A, Site B]` appended to titles so the source is visible in one list. |
| `data/ddl.json` | Separate direct-download feed for Hydra-supported DDL hosts (currently IGG → GoFile/1Fichier). |
| `data/ddl-labeled.json` | DDL feed with the source name appended to each title. |
| `data/catalog.json` | Rich catalogue: title, source(s), page URL, info-hash, DDL URI, seeders, leechers, trackers, size, date. |
| `data/sources.json` | Registry of every listed site: mirrors, kind, enabled/disabled, status, entry count, reason. |
| `data/meta/<site>.json` | Rich per-source records kept so incremental runs do not lose seeders, category, page URL or trackers. Not a Hydra feed. |
| `data/health.json` | Last homepage probe for every registered site (written by `health`). |

Every Hydra feed contains exactly the two top-level fields Hydra expects
(`name`, `downloads`) and exactly the four required entry fields (`title`,
`uris`, `uploadDate`, `fileSize`). The torrent feeds use magnets; `ddl.json`
uses only the DDL hosts listed in `HYDRA_DDL_PREFIXES`.

## Current snapshot (2026-12-02)

| Metric | Value |
| --- | --- |
| Torrent entries | 2,495 |
| Distinct game keys | 2,364 |
| General entries | 1,908 |
| Adult entries | 587 |
| The Pirate Bay (general + adult) | 1,521 |
| With seeders reported | 2,054 |
| With at least one seeder | 1,611 |
| Entries with `N/A` size | 181 |
| Torrents mirrored on 2+ sources | 222 |
| Direct-download entries | 15 |

Per source: The Pirate Bay 1,521; FitGirl 315; CroTorrents 291; Sukebei 205;
Nyaa Games 120; LimeTorrents 113; Tokyo Toshokan 75; 1337x 20; GGBases 20;
PTorrents 20; PCGamesTorrents 20; IGG Games 15 direct-download entries.

This is a snapshot of the pages the builder currently reads, not a full crawl of
every site. The gaps section below explains what is still missing.


## Source selection

Hydra shows every feed you add as a separate source. To let a user choose the
torrent site:

1. Add the per-site feed for the site they want, for example
   `data/sources/fitgirl.json`, `data/sources/1337x.json` or
   `data/sources/pcgamestorrents.json`.
2. For adult games, use `data/sources/ptorrents.json`,
   `data/sources/ggbases.json`, `data/sources/sukebei.json` or
   `data/sources/tokyotosho.json` as separate choices.
3. For general games, `data/sources/nyaa.json` is another selectable tracker.
4. For direct downloads, add `data/ddl.json` (IGG → GoFile/1Fichier); it is
   separate because Hydra handles those hosts with a different downloader.
5. Or add `data/hub.json` for the combined torrent list.
6. Or add `data/hub-labeled.json` if they want one list where each title shows
   which site(s) it came from.

`data/sources.json` lists every site's mirrors and current status, so the hub
can show a source picker without guessing. `data/catalog.json` records each
entry's `sources` and `sourcePages`, which is enough to build a picker that
shows every site carrying the same game.

## Registered sites

### Enabled

| Site | Kind | How it is read | Mirrors |
| --- | --- | --- | --- |
| The Pirate Bay | general + adult | APIBay JSON API, Games (400) and Porn (500) | `thepiratebay.org`, `thepiratebay3.org`, `apibay.org` |
| Tokyo Toshokan | adult | HTML, Hentai (Games) category (`?cat=14`) | `tokyotosho.info`, `tokyotosho.se`, `tokyo-tosho.net` |
| Sukebei Nyaa | adult | RSS search; uses `nyaa:infoHash`, never `/download` | `sukebei.nyaa.si` |
| Nyaa Games | general | `Software - Games` RSS; uses `nyaa:infoHash` | `nyaa.si` |
| LimeTorrents | general | Games listing + detail-page magnets | `limetorrents.fun`, `limetorrents.info`, `limetorrents.zone` |
| FitGirl Repacks | general | WordPress REST API; magnets in posts | `fitgirl-repacks.site` |
| CroTorrents | general | WordPress REST API; magnets in posts | `crotorrents.com` |
| 1337x | general | POST search + detail-page Info Hash | `1337x.pro` (official `.to` is Cloudflare-gated) |
| GGBases | adult | Owner-permitted robots override; `view.so` → `magnet.so` → hash JSON | `ggbases.com`, `ggb.dlgal.com` |
| PTorrents | adult | Game catalogue → `/dl.php` → `.torrent` → magnet | `ptorrents.com` |
| PCGamesTorrents | general | WordPress REST + headless Chromium generator | `pcgamestorrents.com` |
| IGG Games | general / DDL | WordPress posts + headless Chromium generator → GoFile/1Fichier; written to `ddl.json` | `igg-games.com` |

### Listed but disabled (with the reason)

| Site | Mirrors | Why disabled |
| --- | --- | --- |
| TorrentsGames | `torrentsgames.net` | `torrentsgames.net` is parked; `torrentsgames.org` is an Indonesian SEO clone with no torrent or magnet links. |
| GazelleGames | `gazellegames.net` | Private tracker; needs `GAZELLEGAMES_COOKIE`. Adapter stub shipped, disabled by default. |
| Download Games Torrents | `downloadgamestorrents.com` | Redirects to a parking/filter host; no public catalogue. |
| RARBG | `rarbg.to`, `rarbgmirror.com` | Shut down in 2023; remaining domains are parked or clones. |
| TorrentsBees | `torrentsbees.com`, `ww17.torrentsbees.com` | All known domains (com/net/to/org) fail DNS. |
| TorrentSnack Games | `games.torrentsnack.com` | The domain now serves a JavaScript anti-bot challenge with no game catalogue. |
| FapForFun | `fapforfun.net` | 4,281 H-game posts, but downloads go through ouo.io/exe.io human-check shorteners. GGBases republishes FapForFun magnets, so its games are covered there. |
| AniDex | `anidex.info`, `anidex.moe` | Both domains are unreachable from the build environment. |
| Torrents2Download | `torrents2download.com` | HTTP 503 maintenance page (host24hrs.com). |
| xXxAdultTorrent | `xxxadulttorrent.org` | Certificate failure and no working mirror. PTorrents now covers the adult-game gap. |
| Games Torrents | `gamestorrents.tv`, `gamestorrents.app` | `gamestorrents.app` is a JavaScript SPA; its `/en/download/<hash>/` links require a Cloudflare Turnstile check before returning a `.torrent`. |

## Magnet normalisation

The builder fixes the common magnet problems:

- **Base32 "short" hashes** (32 characters, common on Tokyo Toshokan and Nyaa)
  are decoded to the 40-character hex info-hash.
- **No tracker or a single tracker**: the public tracker list in
  `nsfw_hub/config.py` is appended. DHT is enabled by default in libtorrent;
  trackers make peer discovery dependable for clients that keep DHT off or sit
  behind a restrictive NAT.
- **Duplicate trackers** are removed.
- **HTML-escaped magnets** (`&amp;`, `&#038;`) are unescaped.
- **`.torrent`-only sources** are converted by decoding the bencode and taking
  the SHA-1 of the raw `info` dictionary.
- **v2-only 64-hex hashes** are rejected because Hydra's torrent downloader asks
  for a `btih` torrent.

## Direct-download exceptions

Hydra's launcher also maps a small set of direct-download hosts to built-in
downloaders. The validator accepts those URIs only when the caller opts in:

```python
from nsfw_hub.validate import is_supported_ddl_uri, validate_feed

assert is_supported_ddl_uri("https://pixeldrain.com/u/abc")
errors = validate_feed(feed, allow_ddl=True)
```

The supported prefixes live in `HYDRA_DDL_PREFIXES`: `gofile.io`,
`pixeldrain.com`, `datanodes.to`, `mediafire.com`, `fuckingfast.co` /
`fuckingfast.net`, `vikingfile.com`, `vik1ngfile.site`, `rootz.so`,
`filekeeper.net` and `1fichier.com`, plus `archive.org/download/...` and
`*.archive.org/items/...` file URLs.

The main `hub.json`, `hub-labeled.json` and every torrent per-site feed remain
magnet-only, so Hydra's torrent downloader handles them. IGG Games is an enabled
DDL source: its WordPress posts link to a `bluemediafiles` generator, a headless
Chromium waits out the five-second countdown, and the redirect is stored only if
it lands on GoFile or 1Fichier. Those entries are written to `data/ddl.json`,
`data/ddl-labeled.json` and `data/sources/igg.json`; they are deliberately kept
out of `hub.json` so a torrent-only client is not handed a DDL URI.

FapForFun's links are `ouo.io`/`exe.io` shorteners, which Hydra does not map, so
that source stays disabled; GGBases republishes its magnets.

## Usage

Most adapters need only the Python 3.10+ standard library. PCGamesTorrents and
IGG need the optional browser extra:

```bash
python3 -m pip install playwright
python3 -m playwright install --with-deps chromium
```

The builder finds Playwright's Chromium automatically; set `CHROMIUM_PATH` to
override it.

```bash
# Incremental build of every enabled source
python3 -m nsfw_hub build

# One source, for testing
python3 -m nsfw_hub build --source fitgirl --limit 20

# Full rebuild (ignore the previous feed; allows the feed to shrink)
python3 -m nsfw_hub build --full

# Validate every generated feed
python3 -m nsfw_hub check

# List registered sites and mirrors
python3 -m nsfw_hub sources

# Probe every site and write data/health.json
python3 -m nsfw_hub health
```

Useful build options:

| Option | Meaning |
| --- | --- |
| `--source SLUG` | Build one source (repeatable; `all` for every registered site). |
| `--full` | Do not merge the previous feed; allows the feed to shrink. |
| `--force` | Allow a feed to shrink even in incremental mode. |
| `--limit N` | Cap entries per source. |
| `--max-pages N` | Cap listing pages per source. |
| `--workers N` | Fetch sources in parallel (default 4). |
| `--delay SECONDS` | Override the per-host request delay. |
| `--budget N` | Max HTTP requests per source. |
| `--allow-small` | Write feeds with fewer than the minimum entries. |
| `--prune` | Prune stale incremental state. |
| `--dry-run` | Fetch and report without writing. |

## Reliability and maintenance

- **robots.txt is respected by default.** The HTTP client fetches and caches it
  per origin, honours `Crawl-delay`, and refuses disallowed paths. GGBases is
  the one explicit exception: the site owner granted permission for
  `/magnet.so` and `/down.so`, recorded as `robotsOverride` and
  `permissionNote` in `data/sources.json`.
- **Browser isolation.** PCGamesTorrents and IGG use Playwright. A missing
  browser marks only that source `browser-required`; a single slow generator
  page is logged and skipped instead of failing the whole source.
- **Rate limits, retries and a budget.** Each source has a per-host delay, a
  request budget, retry/backoff for 429/5xx, and a timeout.
- **Source isolation.** One broken site cannot fail the run. Its previous feed
  is kept and the failure is recorded in `data/sources.json`.
- **Shrink guard.** An incremental run refuses to replace a feed with one that
  is less than 70% of its previous size. `--full` or `--force` overrides it.
- **Atomic writes.** Feeds and state are written to a temporary file and then
  replaced, so a crash cannot leave a half-written JSON file.
- **Incremental state.** LimeTorrents stores resolved torrent ids so daily runs
  only fetch new detail pages. Other sources merge the previous feed, so older
  entries stay in the feed.
- **Partial runs are safe.** `--source X` updates only X's feed and keeps the
  other sources in the combined hub.

### GitHub Actions

`.github/workflows/update-torrent-hub.yml` runs:

- **Daily at 12:00 UTC — incremental.** Bounded pages, a small worker pool and a
  delay, so a normal day is a short polite update.
- **Weekly on Sunday at 04:17 UTC — full rebuild.** Every page, every source,
  plus validation.

The workflow installs Playwright and Chromium for PCGamesTorrents and IGG, caches
`state/` so incremental state survives between runs, and commits only `data/`.
It checks out `main` and pushes `HEAD:main` explicitly, so scheduled runs still
publish to `main` if the repository default branch is different. The repository
token needs **Settings → Actions → General → Workflow permissions → Read and
write permissions** to push the updated feeds.

## Add a feed to Hydra

After the workflow has pushed `data/`, use the raw URL:

```text
https://raw.githubusercontent.com/SSIT2051/Nsfw-hub-/main/data/hub.json
```

Per-site example:

```text
https://raw.githubusercontent.com/SSIT2051/Nsfw-hub-/main/data/sources/fitgirl.json
```

Direct-download feed:

```text
https://raw.githubusercontent.com/SSIT2051/Nsfw-hub-/main/data/ddl.json
```

In Hydra: **Settings → Download Sources → Add Download Source**, paste the URL,
validate, import.

## What is still missing

### Source coverage

- 12 of the 23 registered sites are enabled. The missing general trackers are
  GazelleGames (private), RARBG (defunct), TorrentsGames (parked/SEO clone),
  TorrentsBees (DNS dead), Download Games Torrents (parking redirect), Games
  Torrents (Turnstile-gated downloads), TorrentSnack (anti-bot challenge) and
  Torrents2Download (503 maintenance). The missing adult sources are FapForFun
  (shortener-only, covered by GGBases), AniDex (unreachable) and xXxAdultTorrent
  (dead). IGG is now enabled as a DDL source, and Nyaa Games adds a second
  general RSS tracker.
- The enabled sources are read as a snapshot, not a full crawl:
  - The Pirate Bay uses the search API, which returns at most 100 rows per query.
    The builder runs 23 game/repack/hentai queries, so it sees a slice of TPB,
    not the whole Games/Porn categories.
  - Tokyo Toshokan page 2 currently returns 403, so only the first 75 rows are
    read.
  - Sukebei is read through 11 search queries, not a full category walk.
  - LimeTorrents reads 3 of ~200 Games pages.
  - FitGirl reads 4 pages of 100 posts.
  - CroTorrents reads 3 pages of 100 posts.
  - 1337x runs 22 search queries, capped at 120 entries per run.
  - GGBases reads 11 category queries, capped at 60 entries per run.
  - PTorrents reads 2 Game pages, capped at 60 entries per run.
  - Nyaa reads the `Software - Games` RSS until it has 120 unique magnets.
  - PCGamesTorrents reads 1 WordPress REST page, capped at 30 browser
    resolutions per run because every entry needs a headless browser.
  - IGG reads 21 game posts and resolves at most 15 GoFile/1Fichier links per
    run because every DDL entry needs a five-second browser countdown.

To index much more, raise `--max-pages` and run a longer full build, or add
pagination to the search-based adapters. A full crawl of LimeTorrents alone is
~8,000 torrents.

### Metadata quality

- 441 torrent entries have no seeder count. FitGirl, CroTorrents, GGBases,
  PTorrents and PCGamesTorrents do not expose seeders/leechers in their pages,
  and TPB search results do not cover every release.
- 181 entries report `N/A` for size.
- There is no torrent liveness check. A valid magnet can point at a swarm with
  no peers; Hydra's green dot means the protocol is supported, not that peers
  exist.
- Title matching is fuzzy. `matchKey` groups 79 games with more than one
  torrent, but editions such as "Game", "Game Deluxe Edition" and "Game
  Repack" can still be separate keys.
- Dates for LimeTorrents are derived from relative text ("48 minutes ago") when
  the detail page has no absolute date.

### Operational

- The work is merged to `main` (PRs #1–#3). The `Tests` workflow passes on
  `main`, and the `Update torrent hub` workflow has been run on `main` with
  both a full source set and a single-source incremental run. Both runs
  validated the feeds and pushed a data commit to `main`.
- The repository default branch is currently `openhands/torrent-sources`; the
  maintenance job checks out and pushes `main` explicitly. Change the default
  branch to `main` in Settings if you want the repository landing page and
  scheduled workflow source to use `main` directly.
- The latest raw feeds are served from `main` and are listed below.
- The daily run is capped at 200 entries per source and 1 listing page; the
  weekly run is capped at 4 pages. The browser-backed and search-backed
  adapters apply their own lower caps. These caps keep the schedule polite but
  mean the index grows slowly.
- Mirrors are listed in `data/sources.json`, but the adapters use each site's
  primary live domain. There is no automatic mirror failover.
- There is no web UI; the hub is JSON feeds plus a catalogue.

## Limitations

- Torrents are community content. A torrent can be dead even when its magnet is
  valid; Hydra's green dot means the hoster/protocol is supported, not that peers
  exist.
- The enabled sources are the ones that were reachable and publish magnets or
  supported DDL links without authentication or a robots violation at build
  time. The disabled list is kept honest in `data/sources.json`.
- GazelleGames requires a logged-in cookie. Provide `GAZELLEGAMES_COOKIE` and the
  adapter can be wired to the site's session API.
- 1337x's official domains are Cloudflare-gated; the adapter uses the working
  `1337x.pro` mirror.
- PCGamesTorrents and IGG need Playwright and Chromium. Without them those
  sources report `browser-required`; the other feeds still build.
- IGG's DDL links point at GoFile/1Fichier. Hydra supports those hosts, but they
  are not torrents: the file is downloaded by Hydra's host-specific downloader,
  not by its BitTorrent client.
- `fileSize` is the size reported by the source; releases can differ slightly.
  Unknown sizes are written as `N/A`, which Hydra accepts.

## Legal

This project only reads public pages and public APIs. It does not host, mirror
or re-upload any file. The generated JSON contains links that the sources
themselves publish. Respect each site's terms, the rights of the content owners,
and the law where you live. The content is intended for adults only.
