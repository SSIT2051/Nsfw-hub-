# NSFW Torrent Hub — a Hydra Launcher torrent source hub

A reproducible builder for [Hydra Launcher](https://hydralauncher.gg/) download
sources that index game torrents from several public trackers. It normalises
every result into a valid `magnet:` URI, writes one strict Hydra feed per site,
and also writes a combined hub feed.

The important Hydra detail: **Hydra only enables its torrent downloader for URIs
that start with `magnet:`** (`getDownloadersForUri` in the launcher). A plain
`.torrent` URL produces no downloader. This builder therefore converts every
result to a magnet, including `.torrent`-only sources (bencode decode → SHA-1 of
the raw `info` dictionary) and sources that publish 32-character base32
info-hashes.

## What you get

| File | Purpose |
| --- | --- |
| `data/hub.json` | Combined feed: every torrent, de-duplicated by info-hash. Add this to Hydra for everything. |
| `data/sources/<site>.json` | One feed per site. Add only the sites you want; this is the source-selection mechanism. |
| `data/hub-labeled.json` | Combined feed with `[Site A, Site B]` appended to titles so the source is visible in one list. |
| `data/catalog.json` | Rich catalogue: title, source(s), page URL, info-hash, seeders, leechers, trackers, size, date. |
| `data/sources.json` | Registry of every listed site: mirrors, kind, enabled/disabled, status, entry count, reason. |
| `data/health.json` | Last homepage probe for every registered site (written by `health`). |

Every Hydra feed contains exactly the two top-level fields Hydra expects
(`name`, `downloads`) and exactly the four required entry fields (`title`,
`uris`, `uploadDate`, `fileSize`). `uris` is always a magnet.

## Source selection

Hydra shows every feed you add as a separate source. To let a user choose the
torrent site:

1. Add the per-site feed for the site they want, for example
   `data/sources/fitgirl.json` or `data/sources/tokyotosho.json`.
2. Or add `data/hub.json` for the combined list.
3. Or add `data/hub-labeled.json` if they want one list where each title shows
   which site(s) it came from.

`data/sources.json` lists every site's mirrors and current status, so the hub
can show a source picker without guessing.

## Registered sites

### Enabled

| Site | Kind | How it is read | Mirrors |
| --- | --- | --- | --- |
| The Pirate Bay | general + adult | APIBay JSON API, Games (400) and Porn (500) | `thepiratebay.org`, `thepiratebay3.org`, `apibay.org` |
| Tokyo Toshokan | adult | HTML, Hentai (Games) category (`?cat=14`) | `tokyotosho.info`, `tokyotosho.se`, `tokyo-tosho.net` |
| Sukebei Nyaa | adult | RSS search; uses `nyaa:infoHash`, never `/download` | `sukebei.nyaa.si` |
| LimeTorrents | general | Games listing + detail-page magnets | `limetorrents.fun`, `limetorrents.info`, `limetorrents.zone` |
| FitGirl Repacks | general | WordPress REST API; magnets in posts | `fitgirl-repacks.site` |
| CroTorrents | general | WordPress REST API; magnets in posts | `crotorrents.com` |

### Listed but disabled (with the reason)

| Site | Mirrors | Why disabled |
| --- | --- | --- |
| TorrentsGames | `torrentsgames.net`, `ww38.torrentsgames.net` | Domain 302-redirects to a parking/mirror host that timed out; no verified feed. |
| GazelleGames | `gazellegames.net` | Private tracker; needs `GAZELLEGAMES_COOKIE`. Adapter stub shipped, disabled by default. |
| Download Games Torrents | `downloadgamestorrents.com` | HTTP 401 to non-browser clients. |
| RARBG | `rarbg.to`, `rarbgmirror.com` | Shut down in 2023; remaining domains are parked/clones. |
| TorrentsBees | `torrentsbees.com`, `ww17.torrentsbees.com` | Parking redirect; timed out. |
| TorrentSnack Games | `games.torrentsnack.com` | Domain does not resolve (HTTP 000). |
| FapForFun | `fapforfun.net` | Publishes direct DDL (Pixeldrain), not torrents. |
| AniDex | `anidex.info` | No response (HTTP 000). |
| GGBases | `ggbases.com`, `ggb.dlgal.com` | `robots.txt` disallows `/magnet.so` and `/down.so`; magnets cannot be resolved without breaking the site's rules. |
| Torrents2Download | `torrents2download.com` | HTTP 503 maintenance page. |
| PCGamesTorrents | `pcgamestorrents.com` | Torrent button points at an obfuscated `url-generator.php` page that did not expose a magnet or `.torrent`. |
| 1337x | `1337x.to`, `1337x.st`, `x1337x.ws` | Cloudflare 403 to non-browser clients. |
| xXxAdultTorrent | `xxxadulttorrent.org` | No response (HTTP 000). |
| IGG Games | `igg-games.com` | Direct DDL links, not magnets. |
| Games Torrents | `gamestorrents.tv`, `gamestorrents.app` | JavaScript SPA with no server-rendered torrent links. |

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

## Usage

No third-party runtime dependencies; Python 3.10+ standard library only.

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

- **robots.txt is respected.** The HTTP client fetches and caches it per origin,
  honours `Crawl-delay`, and refuses disallowed paths. GGBases is disabled
  because its robots rules block the magnet endpoints.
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

The workflow caches `state/` so incremental state survives between runs. It
commits only `data/`. Enable **Settings → Actions → General → Workflow
permissions → Read and write permissions** so the workflow can push the
updated feeds.

## Add a feed to Hydra

After the workflow has pushed `data/`, use the raw URL:

```text
https://raw.githubusercontent.com/SSIT2051/Nsfw-hub-/main/data/hub.json
```

Per-site example:

```text
https://raw.githubusercontent.com/SSIT2051/Nsfw-hub-/main/data/sources/fitgirl.json
```

In Hydra: **Settings → Download Sources → Add Download Source**, paste the URL,
validate, import.

## Limitations

- Torrents are community content. A torrent can be dead even when its magnet is
  valid; Hydra's green dot means the hoster/protocol is supported, not that peers
  exist.
- The enabled sources are the ones that were reachable and publish magnets
  without authentication or a robots violation at build time. The disabled list
  is kept honest in `data/sources.json`.
- GazelleGames requires a logged-in cookie. Provide `GAZELLEGAMES_COOKIE` and the
  adapter can be wired to the site's session API.
- 1337x is behind Cloudflare and needs a browser/proxy transport; it is listed
  but not enabled.
- `fileSize` is the size reported by the source; releases can differ slightly.
  Unknown sizes are written as `N/A`, which Hydra accepts.

## Legal

This project only reads public pages and public APIs. It does not host, mirror
or re-upload any file. The generated JSON contains links that the sources
themselves publish. Respect each site's terms, the rights of the content owners,
and the law where you live. The content is intended for adults only.
