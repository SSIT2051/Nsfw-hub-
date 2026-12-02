import json
from pathlib import Path

from nsfw_hub.build import _write_combined, load_previous_feed, merge_by_infohash, normalize_items
from nsfw_hub.build import BuildOptions
from nsfw_hub.models import TorrentItem
from nsfw_hub.registry import get_source

MAGNET_A = "magnet:?xt=urn:btih:" + "a" * 40
MAGNET_B = "magnet:?xt=urn:btih:" + "b" * 40


def test_merge_by_infohash_new_overrides_old():
    old = [TorrentItem(title="Old", page_url="", source="s", magnet=MAGNET_A, infohash="a" * 40)]
    new = [TorrentItem(title="New", page_url="", source="s", magnet=MAGNET_A, infohash="a" * 40)]
    merged = merge_by_infohash(old, new)
    assert len(merged) == 1
    assert merged[0].title == "New"


def test_load_previous_feed(tmp_path):
    source_dir = tmp_path / "sources"
    source_dir.mkdir()
    feed = {
        "name": "Test",
        "downloads": [
            {
                "title": "Game",
                "uris": [MAGNET_A],
                "uploadDate": "2026-12-02T00:00:00Z",
                "fileSize": "1.00 GB",
            }
        ],
    }
    (source_dir / "s.json").write_text(json.dumps(feed))
    items = load_previous_feed(tmp_path, "s")
    assert len(items) == 1
    assert items[0].infohash == "a" * 40


def test_normalize_items_rejects_duplicates():
    spec = get_source("fitgirl")
    items = [
        TorrentItem(title="Game", page_url="", source="x", magnet=MAGNET_A),
        TorrentItem(title="Game duplicate", page_url="", source="x", magnet=MAGNET_A),
    ]
    normalized = normalize_items(items, spec, http=None)  # type: ignore[arg-type]
    assert len(normalized) == 1
    assert normalized[0].source == "fitgirl"
    assert normalized[0].magnet.startswith("magnet:?xt=urn:btih:")


def test_write_combined(tmp_path):
    items = [
        TorrentItem(
            title="Game",
            page_url="https://a.test/1",
            source="apibay",
            magnet=MAGNET_A,
            infohash="a" * 40,
            file_size="1.00 GB",
            upload_date="2026-12-02T00:00:00Z",
        ),
        TorrentItem(
            title="Game",
            page_url="https://b.test/1",
            source="fitgirl",
            magnet=MAGNET_A,
            infohash="a" * 40,
            file_size="1.00 GB",
            upload_date="2026-12-02T00:00:00Z",
        ),
        TorrentItem(
            title="Other",
            page_url="https://c.test/1",
            source="apibay",
            magnet=MAGNET_B,
            infohash="b" * 40,
            file_size="2.00 GB",
            upload_date="2026-12-01T00:00:00Z",
        ),
    ]
    errors: list[str] = []
    written = _write_combined(BuildOptions(output_dir=tmp_path), items, errors)
    assert not errors
    assert (tmp_path / "hub.json").exists()
    hub = json.loads((tmp_path / "hub.json").read_text())
    assert len(hub["downloads"]) == 2
    labeled = json.loads((tmp_path / "hub-labeled.json").read_text())
    assert any("[" in entry["title"] for entry in labeled["downloads"])
