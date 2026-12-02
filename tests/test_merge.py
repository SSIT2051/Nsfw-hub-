from nsfw_hub.merge import combine_items, dedupe_items, to_catalog, to_feed, to_labeled_feed
from nsfw_hub.models import TorrentItem

MAGNET_A = "magnet:?xt=urn:btih:" + "a" * 40
MAGNET_B = "magnet:?xt=urn:btih:" + "b" * 40


def _item(source, magnet, title, seeders=0, trackers=1):
    return TorrentItem(
        title=title,
        page_url=f"https://{source}.test/item",
        source=source,
        magnet=magnet,
        file_size="1.00 GB",
        upload_date="2026-12-02T00:00:00Z",
        seeders=seeders,
        infohash=magnet.split(":")[-1],
        trackers=[f"udp://t{i}.test/announce" for i in range(trackers)],
    )


def test_dedupe_keeps_best_copy_per_source():
    items = [
        _item("a", MAGNET_A, "Game", seeders=1),
        _item("a", MAGNET_A, "Game", seeders=10),
        _item("b", MAGNET_A, "Game", seeders=2),
    ]
    deduped = dedupe_items(items)
    assert len(deduped) == 2
    assert max(item.seeders for item in deduped if item.source == "a") == 10


def test_combine_merges_sources():
    items = [
        _item("a", MAGNET_A, "Game", seeders=1, trackers=2),
        _item("b", MAGNET_A, "Game", seeders=10, trackers=2),
        _item("c", MAGNET_B, "Other", seeders=5, trackers=2),
    ]
    combined = combine_items(items)
    assert len(combined) == 2
    game = next(item for item in combined if item.infohash == "a" * 40)
    assert game.seeders == 10
    assert game.extra["sources"] == ["a", "b"]


def test_to_feed_is_strict_and_sorted():
    feed = to_feed("Test", [_item("a", MAGNET_A, "Game", seeders=1), _item("a", MAGNET_B, "Other", seeders=9)])
    assert set(feed) == {"name", "downloads"}
    assert all(set(entry) == {"title", "uris", "uploadDate", "fileSize"} for entry in feed["downloads"])
    assert feed["downloads"][0]["title"] == "Other"


def test_labeled_feed_shows_sources():
    item = _item("a", MAGNET_A, "Game")
    item.extra["sources"] = ["a", "b"]
    feed = to_labeled_feed("Test", [item], {"a": "Source A", "b": "Source B"})
    assert feed["downloads"][0]["title"] == "Game [Source A, Source B]"


def test_catalog_carries_sources():
    item = _item("a", MAGNET_A, "Game")
    item.extra["sources"] = ["a", "b"]
    catalog = to_catalog([item])
    assert catalog["entries"][0]["sources"] == ["a", "b"]
