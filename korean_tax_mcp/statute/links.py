"""기존 이름으로 같은 함수와 객체를 제공한다."""
# ruff: noqa: F401
from .edition import _ttl_cache
from ..lawcore.links import (
    re,
    _jo_str,
    _list,
    normalize_article,
    _get,
    _versions,
    as_of_or_today,
    jo6,
    today,
    version,
    _full_units,
    article,
    _three_tier,
    _three_tier_rows,
    _DEF_RE,
    _phrase_defs,
    links,
    tiers,
)
from .. import net
from concurrent.futures import ThreadPoolExecutor
