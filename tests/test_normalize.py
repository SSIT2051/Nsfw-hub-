import re

from nsfw_hub.normalize import (
    clean_title,
    format_bytes,
    is_junk_title,
    looks_like_game,
    match_key,
    normalize_date,
    normalize_size,
    parse_relative_date,
    parse_size_to_bytes,
)


def test_size_parsing_and_formatting():
    assert parse_size_to_bytes("1,006.23 MB") == int(1006.23 * 1024**2)
    assert normalize_size("1,73 GB") == "1.73 GB"
    assert normalize_size("183.27MB") == "183.3 MB"
    assert normalize_size("1.50 GB") == "1.50 GB"
    assert normalize_size("N/A") == "N/A"
    assert normalize_size(1024**3) == "1.00 GB"
    assert format_bytes(0) == "N/A"


def test_date_normalisation():
    assert normalize_date("2026-12-02T13:52:01") == "2026-12-02T13:52:01Z"
    assert normalize_date("2026-12-02 17:37 UTC") == "2026-12-02T17:37:00Z"
    assert normalize_date("Wed, 02 Dec 2026 17:31:41 GMT") == "2026-12-02T17:31:41Z"
    assert normalize_date(1791219579) == "2026-10-05T16:59:39Z"


def test_relative_dates():
    value = parse_relative_date("48 minutes ago")
    assert value and re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$", value)
    assert parse_relative_date("not a date") is None


def test_title_cleanup():
    assert clean_title("[PC Game] Gta Vice City (Multi5) TNT Village - Torrent Download") == (
        "Gta Vice City (Multi5) TNT Village"
    )
    assert clean_title("Warhammer 40,000: Dawn of War IV Torrent Download") == (
        "Warhammer 40,000: Dawn of War IV"
    )


def test_match_key_groups_versions_and_groups():
    assert match_key("Game v1.2 [FitGirl Repack]") == "game"
    assert match_key("Game (2024) RUNE") == "game"


def test_junk_and_game_detection():
    assert is_junk_title("Upcoming Repacks")
    assert is_junk_title("Game Soundtrack")
    assert not is_junk_title("Game of the Year Edition")
    assert looks_like_game("Hentai RPG")
    assert not looks_like_game("A Movie")
