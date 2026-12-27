"""기존 이름으로 같은 함수와 객체를 제공한다."""
# ruff: noqa: F401
from ..lawcore.edition import (
    re,
    urllib,
    datetime,
    timedelta,
    timezone,
    _list,
    _name_key,
    normalize_article,
    NoKey,
    _get,
    _ttl_cache,
    jo6,
    _versions,
    KST,
    today,
    today_date,
    as_of_or_today,
    version_row,
    version,
    upcoming,
    name_notes,
    _en_versions,
)
from .._law_host import os, ssl, partial, _oc, _drf_source, CTX, DRF, _CACHE_TTL, get_setting
from .. import _mask_oc, scrub_oc, net, lawsource
