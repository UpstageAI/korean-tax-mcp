"""기존 이름으로 같은 함수와 객체를 제공한다."""
# ruff: noqa: F401
from .edition import _ttl_cache
from ..lawcore.law_text import jo_label as _jo_str
from ..lawcore.addenda import (
    re,
    _texts,
    _AMEND_TAG,
    _article_mentioned,
    _list,
    _name_key,
    normalize_article,
    _versions,
    as_of_or_today,
    jo6,
    today,
    version,
    _eflaw,
    _jo,
    history,
    _ADDENDA_HEADING,
    _ADDENDA_OWNER,
    _ADDENDA_ITEM,
    _ADDENDA_SECTION_TITLE,
    _AMENDMENT_START,
    _QUOTED_LAW,
    _OMITTED_ARTICLES,
    _addenda_text,
    _foreign_amendment_excerpt,
    _amendment_mentions_article,
    _own_article_addenda,
    edition_addenda,
    addenda,
    addenda_for_event,
    _fetch_law_articles_with_addenda,
)
from .. import net, reading
from ..core import law_article
from concurrent.futures import ThreadPoolExecutor
