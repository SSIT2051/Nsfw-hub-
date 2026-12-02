import json
import re

from nsfw_hub.adapters.apibay import parse_apibay
from nsfw_hub.adapters.limetorrents import parse_limetorrents_detail, parse_limetorrents_listing
from nsfw_hub.adapters.igg import parse_igg_ddl
from nsfw_hub.adapters.nyaa import parse_nyaa_rss
from nsfw_hub.adapters.sukebei import parse_sukebei_rss
from nsfw_hub.adapters.ggbases import parse_listing as parse_ggbases_listing
from nsfw_hub.adapters.pcgamestorrents import parse_wp_posts as parse_pcgt_posts
from nsfw_hub.adapters.ptorrents import parse_listing as parse_ptorrents_listing
from nsfw_hub.adapters.tokyotosho import parse_tokyotosho
from nsfw_hub.adapters.x1337 import parse_detail as parse_1337x_detail
from nsfw_hub.adapters.x1337 import parse_search as parse_1337x_search
from nsfw_hub.adapters.wordpress import parse_wp_post

ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


def test_parse_apibay(fixtures):
    payload = json.loads((fixtures / "apibay.json").read_text())
    items = parse_apibay(payload, category="400")
    assert len(items) == 2
    assert items[0].infohash == "9905cf212a61e6b8393cf6f16d99bd286b4beadf"
    assert items[0].seeders == 149
    assert items[0].file_size == "1.26 GB"
    assert all(item.magnet.startswith("magnet:?xt=urn:btih:") for item in items)


def test_parse_tokyotosho(fixtures):
    items = parse_tokyotosho((fixtures / "tokyotosho.html").read_text())
    assert len(items) == 2
    assert items[0].infohash == "3e66ccd2fc18e9d770c51851e7d9fe41a12abfdf"
    assert items[0].seeders == 4
    assert items[0].leechers == 2
    assert items[0].file_size == "183.3 MB"
    assert ISO_RE.match(items[0].upload_date)
    assert items[0].page_url.endswith("details.php?id=2157199")


def test_parse_igg_ddl(fixtures):
    links = parse_igg_ddl((fixtures / "igg_post.html").read_text())
    assert [label for label, _ in links] == ["GoFile", "1Fichier"]
    assert links[0][1].endswith("url=gofile123")


def test_parse_nyaa_games(fixtures):
    items = parse_nyaa_rss((fixtures / "nyaa_games.xml").read_text())
    assert len(items) == 1
    assert items[0].infohash == "acdc6d4eceecb103a8c7056fa9fb39398a5bf38f"
    assert items[0].seeders == 3
    assert items[0].category == "Software - Games"


def test_parse_sukebei_skips_videos(fixtures):
    items = parse_sukebei_rss((fixtures / "sukebei.xml").read_text())
    assert len(items) == 1
    assert items[0].infohash == "5daf2aceea653e8c9c0a3afca28eef74754c41bc"
    assert items[0].seeders == 45
    assert items[0].category == "Art - Games"


def test_parse_limetorrents(fixtures):
    rows = parse_limetorrents_listing((fixtures / "limetorrents_listing.html").read_text())
    assert len(rows) == 1
    assert rows[0]["id"] == "123"
    assert "%20" in rows[0]["page_url"]
    assert rows[0]["seeders"] == 7

    item = parse_limetorrents_detail(
        (fixtures / "limetorrents_detail.html").read_text(), rows[0]
    )
    assert item is not None
    assert item.infohash == "cbb6a670a1fdb6aa7996b64c7178e94ad1166d0e"
    assert item.file_size == "14.8 GB"
    assert ISO_RE.match(item.upload_date)


def test_parse_fitgirl_post(fixtures):
    posts = json.loads((fixtures / "wp_fitgirl.json").read_text())
    item = parse_wp_post(posts[0], source="fitgirl", category="Repack")
    assert item is not None
    assert item.title == "Game A – v1.0"
    assert item.file_size == "37.0 GB"
    assert item.infohash == "c7f181b1a587bc54d8d2ff3de25930b5509317d1"
    assert parse_wp_post(posts[1], source="fitgirl", category="Repack") is None


def test_parse_crotorrents_post(fixtures):
    posts = json.loads((fixtures / "wp_crotorrents.json").read_text())
    item = parse_wp_post(posts[0], source="crotorrents", category="Torrent")
    assert item is not None
    assert item.title == "Game B"
    assert item.file_size == "N/A"
    assert item.infohash == "9af86b4ca6446cb21503b2355d58c42cc1a18fc7"


def test_parse_1337x_search(fixtures):
    rows = parse_1337x_search((fixtures / "x1337_search.html").read_text())
    assert len(rows) == 2
    assert rows[0][0] == "13973615"
    assert rows[0][2].startswith("https://1337x.pro/torrent/13973615/")


def test_parse_1337x_detail(fixtures):
    item = parse_1337x_detail(
        (fixtures / "x1337_detail.html").read_text(),
        "13973615",
        "Pokemon-Legends-Z-A",
        "https://1337x.pro/torrent/13973615/Pokemon-Legends-Z-A",
    )
    assert item is not None
    assert item.infohash == "6437193f74fd3d62ce54ae7a684a9b6eb35ae328"
    assert item.file_size == "2.40 GB"
    assert item.seeders == 2237
    assert item.leechers == 139
    assert item.category == "Games"
    assert item.magnet.startswith("magnet:?xt=urn:btih:")


def test_parse_ggbases_listing(fixtures):
    rows = parse_ggbases_listing((fixtures / "ggbases_listing.html").read_text())
    assert len(rows) == 1
    assert rows[0]["id"] == "131334"
    assert rows[0]["title"] == "[RPG] Shadowfall [JP-EN-CH]"
    assert rows[0]["size"] == "1.70G"
    assert rows[0]["publisher"] == "FapForFun"


def test_parse_pcgamestorrents_posts(fixtures):
    payload = json.loads((fixtures / "pcgamestorrents_posts.json").read_text())
    posts = parse_pcgt_posts(payload)
    assert len(posts) == 1
    assert posts[0]["title"] == "Cities Skylines II Park Adventures-RUNE"
    assert posts[0]["generator"].startswith("https://magnet.urlbluemedia.shop/url-generator.php?url=")
    assert posts[0]["size"] == "10.5 GB"


def test_parse_ptorrents_listing(fixtures):
    rows = parse_ptorrents_listing((fixtures / "ptorrents_listing.html").read_text())
    assert len(rows) == 1
    assert rows[0]["title"] == "GIRLDIVERS (Sweet Cakes Games)"
    assert rows[0]["size"] == "4.85 GB"
    assert rows[0]["url"].endswith("girldivers-sweet-cakes-games.html")
