"""기존 이름으로 같은 함수와 객체를 제공한다."""
# ruff: noqa: F401
from ..lawcore.law_toc import (
    re,
    _HEAD_KIND_RE,
    _heading_kind,
    _heading_level,
    _clean_heading_name,
    is_deleted_article,
    toc_outline,
)
