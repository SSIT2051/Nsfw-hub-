"""NSFW Hub — a Hydra Launcher torrent source aggregator.

The package collects publicly listed game torrents from several sites,
normalises every result into a valid ``magnet:`` URI (Hydra only enables its
torrent downloader for magnets), and writes one strict Hydra feed per source
plus a combined hub feed.
"""

__version__ = "1.0.0"
