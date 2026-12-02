"""Adapter registry."""

from __future__ import annotations

from .apibay import APIBayAdapter
from .base import BaseAdapter, FetchContext
from .crotorrents import CroTorrentsAdapter
from .fitgirl import FitGirlAdapter
from .gazellegames import GazelleGamesAdapter
from .ggbases import GGBasesAdapter
from .igg import IGGAdapter
from .limetorrents import LimeTorrentsAdapter
from .nyaa import NyaaAdapter
from .pcgamestorrents import PCGamesTorrentsAdapter
from .ptorrents import PTorrentsAdapter
from .sukebei import SukebeiAdapter
from .tokyotosho import TokyoToshoAdapter
from .x1337 import X1337Adapter

ADAPTERS: dict[str, type[BaseAdapter]] = {
    "apibay": APIBayAdapter,
    "tokyotosho": TokyoToshoAdapter,
    "sukebei": SukebeiAdapter,
    "limetorrents": LimeTorrentsAdapter,
    "fitgirl": FitGirlAdapter,
    "crotorrents": CroTorrentsAdapter,
    "gazellegames": GazelleGamesAdapter,
    "ggbases": GGBasesAdapter,
    "igg": IGGAdapter,
    "nyaa": NyaaAdapter,
    "pcgamestorrents": PCGamesTorrentsAdapter,
    "ptorrents": PTorrentsAdapter,
    "1337x": X1337Adapter,
}


def get_adapter(slug: str) -> type[BaseAdapter]:
    try:
        return ADAPTERS[slug]
    except KeyError as exc:
        raise KeyError(f"no adapter for source: {slug}") from exc


__all__ = ["ADAPTERS", "BaseAdapter", "FetchContext", "get_adapter"]
