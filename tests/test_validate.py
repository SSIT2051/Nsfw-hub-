import pytest

from nsfw_hub.validate import (
    FeedValidationError,
    assert_feed_sane,
    is_supported_ddl_uri,
    validate_feed,
)

VALID_MAGNET = "magnet:?xt=urn:btih:" + "a" * 40


def _feed(uri=VALID_MAGNET, date="2026-12-02T00:00:00Z"):
    return {
        "name": "Test",
        "downloads": [
            {
                "title": "Game",
                "uris": [uri],
                "uploadDate": date,
                "fileSize": "1.00 GB",
            }
        ],
    }


def test_valid_feed_passes():
    assert validate_feed(_feed()) == []


def test_non_magnet_is_rejected():
    errors = validate_feed(_feed("https://example.test/game.torrent"))
    assert any("not a magnet" in error for error in errors)


def test_duplicate_uri_is_rejected():
    feed = _feed()
    feed["downloads"].append(dict(feed["downloads"][0]))
    errors = validate_feed(feed)
    assert any("duplicate uri" in error for error in errors)


def test_bad_date_is_rejected():
    errors = validate_feed(_feed(date="yesterday"))
    assert any("uploadDate" in error for error in errors)


def test_missing_field_is_rejected():
    feed = _feed()
    del feed["downloads"][0]["fileSize"]
    errors = validate_feed(feed)
    assert any("missing keys" in error for error in errors)


def test_shrink_guard():
    with pytest.raises(FeedValidationError):
        assert_feed_sane(1, 100, full=False, force=False, min_ratio=0.7)
    assert_feed_sane(1, 100, full=False, force=True, min_ratio=0.7)
    assert_feed_sane(1, 100, full=True, force=False, min_ratio=0.7)


def test_supported_ddl_hosts():
    assert is_supported_ddl_uri("https://pixeldrain.com/u/abc")
    assert is_supported_ddl_uri("https://gofile.io/d/abc")
    assert is_supported_ddl_uri("https://www.mediafire.com/file/abc/game.zip")
    assert is_supported_ddl_uri("https://archive.org/download/item/game.zip")
    assert not is_supported_ddl_uri("https://example.test/game.zip")
    assert not is_supported_ddl_uri(VALID_MAGNET)


def test_ddl_uri_requires_explicit_exception():
    feed = _feed("https://pixeldrain.com/u/abc")
    assert any("not a magnet" in error for error in validate_feed(feed))
    assert validate_feed(feed, allow_ddl=True) == []
