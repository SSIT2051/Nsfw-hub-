from nsfw_hub.build import dedupe_ddl, merge_items, normalize_items
from nsfw_hub.merge import to_feed
from nsfw_hub.models import SourceSpec, TorrentItem
from nsfw_hub.validate import validate_feed


def _spec() -> SourceSpec:
    return SourceSpec(
        slug="igg",
        name="IGG Games",
        homepage="https://igg-games.com/",
        mirrors=["https://igg-games.com/"],
        kind="general",
        adapter="igg",
        ddl=True,
    )


def test_normalize_and_validate_ddl_item():
    item = TorrentItem(
        title="GrimKeep",
        page_url="https://igg-games.com/grimkeep-free-download.html",
        source="igg",
        ddl_uri="https://gofile.io/d/abc123",
        file_size="4.2 GB",
        upload_date="",
    )
    out = normalize_items([item], _spec(), None)
    assert len(out) == 1
    assert out[0].magnet is None
    assert out[0].infohash is None
    assert out[0].ddl_uri == "https://gofile.io/d/abc123"

    feed = to_feed("DDL", out)
    assert feed["downloads"][0]["uris"] == ["https://gofile.io/d/abc123"]
    assert validate_feed(feed, allow_ddl=True) == []
    assert validate_feed(feed) != []


def test_normalize_ddl_rejects_unsupported_host():
    item = TorrentItem(
        title="GrimKeep",
        page_url="https://igg-games.com/grimkeep-free-download.html",
        source="igg",
        ddl_uri="https://example.com/file.zip",
        file_size="4.2 GB",
        upload_date="",
    )
    assert normalize_items([item], _spec(), None) == []


def test_merge_and_dedupe_ddl_items():
    first = TorrentItem(
        title="GrimKeep",
        page_url="https://igg-games.com/grimkeep-free-download.html",
        source="igg",
        ddl_uri="https://gofile.io/d/abc123",
    )
    second = TorrentItem(
        title="GrimKeep",
        page_url="https://igg-games.com/grimkeep-free-download.html",
        source="igg",
        ddl_uri="https://gofile.io/d/abc123",
    )
    assert len(merge_items([first], [second], ddl=True)) == 1
    assert len(dedupe_ddl([first, second])) == 1
