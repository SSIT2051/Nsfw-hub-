import pytest

from nsfw_hub.magnet import (
    MagnetError,
    build_magnet,
    infohash_from_magnet,
    is_valid_magnet,
    normalize_hash,
    normalize_magnet,
    parse_magnet,
    torrent_to_magnet,
)


def test_hex_hash_is_lowercased():
    assert normalize_hash("A" * 40) == "a" * 40


def test_base32_hash_is_converted():
    assert (
        normalize_hash("HZTMZUX4DDU5O4GFDBI6PWP6IGQSVP67")
        == "3e66ccd2fc18e9d770c51851e7d9fe41a12abfdf"
    )
    assert (
        normalize_hash("4MC2YT5NYBCEHGXBF3F2TPU2NQFSRLRP")
        == "e305ac4fadc044439ae12ecba9be9a6c0b28ae2f"
    )


def test_v2_only_hash_is_rejected():
    with pytest.raises(MagnetError):
        normalize_hash("a" * 64)


def test_invalid_hash_is_rejected():
    with pytest.raises(MagnetError):
        normalize_hash("not-a-hash")


def test_magnet_roundtrip_adds_trackers_and_name():
    magnet, parsed = normalize_magnet("magnet:?xt=urn:btih:" + "A" * 40, title="Game: Test")
    assert parsed.infohash == "a" * 40
    assert parsed.display_name == "Game: Test"
    assert len(parsed.trackers) >= 6
    assert "dn=Game%3A%20Test" in magnet
    assert is_valid_magnet(magnet)
    assert infohash_from_magnet(magnet) == "a" * 40


def test_single_tracker_is_augmented_and_deduplicated():
    uri = (
        "magnet:?xt=urn:btih:"
        + "a" * 40
        + "&tr=udp%3A%2F%2Ftracker.example%2Fannounce"
        + "&tr=udp%3A%2F%2Ftracker.example%2Fannounce"
    )
    _, parsed = normalize_magnet(uri)
    assert parsed.trackers.count("udp://tracker.example/announce") == 1
    assert len(parsed.trackers) >= 6


def test_html_escaped_magnet_is_decoded():
    uri = "magnet:?xt=urn:btih:" + "a" * 40 + "&amp;dn=Game+Name"
    magnet, parsed = normalize_magnet(uri)
    assert parsed.display_name == "Game Name"
    assert "dn=Game%20Name" in magnet


def test_build_magnet_rejects_bad_hash():
    with pytest.raises(MagnetError):
        build_magnet("nope")


def test_torrent_to_magnet(fixtures):
    data = (fixtures / "sample.torrent").read_bytes()
    magnet, infohash, name, trackers = torrent_to_magnet(data)
    assert infohash == "844c49cf70e53e08ab9a827a280be17ba738480e"
    assert name == "test-game.iso"
    assert "http://tracker.test/announce" in trackers
    assert "udp://tracker2.test:6969/announce" in trackers
    assert is_valid_magnet(magnet)


def test_parse_magnet_requires_btih():
    with pytest.raises(MagnetError):
        parse_magnet("magnet:?dn=Game")
