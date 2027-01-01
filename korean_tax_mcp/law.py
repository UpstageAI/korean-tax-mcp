"""법제처 법령 조회의 기존 진입점. 조회 구현은 lawcore에 둔다.

시행본·기준일은 edition.py, 조문 본문·목차는 text.py, 위임·연결은 links.py,
부칙·연혁은 addenda.py, 조문 찾기는 find.py에 둔다. 이곳에서 예전 이름으로
같은 함수·표·캐시를 제공하며, 조회원이나 시계가 바뀌면 캐시를 함께 비운다.

법제처 조회에는 https://open.law.go.kr 에서 발급받은 본인 인증키(환경변수 LAW_OC)를 쓴다.
"""
# ruff: noqa: F401 — 기존 law 이름을 직접 다시 내보낸다.
import json
import math
import os
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from functools import partial

from . import _mask_oc, lawsource, net, reading, scrub_oc
from .core import law_article, law_toc
from .core.law_article import texts as _texts
from .lawcore.runtime import clear_caches
from .settings import get_setting
from .law_text import (
    _AMEND_TAG,
    _ARTICLE_RE,
    _ARTICLE_TITLE_RE,
    _HO_HOL,
    _HO_LINE,
    _HO_MARKER_IN_BLOCK,
    _HO_NUM,
    _HO_ONE,
    _MOK,
    _MOK_LINE,
    _PARA_START,
    _apply_long_article_logic,
    _article_mentioned,
    _build_truncated_body,
    _cut_at_line_break,
    _ho_label,
    _ho_runs,
    _ho_tuple,
    _jo_str,
    _keyword_scope,
    _kw_norm,
    _kw_split,
    _last_cell,
    _list,
    _mok_suffix,
    _name_key,
    _normalize_paragraph_spec,
    _parse_paragraphs,
    _payload_units,
    _pick_paragraph,
    _sentences_with_keywords,
    _split_article_title,
    _split_paragraphs,
    _title_compress,
    _title_score,
    _추출_호_본문,
    _항_내_호_목록,
    _항_번호_파싱,
    _항_범위,
    _항_블록,
    _호_뒤_파싱,
    _호_목_맥락_분할,
    _호_목_분할,
    _호_목록_본문,
    _호_목록_선택,
    _호_목록_파싱,
    _호_문자열_파싱,
    _호_하나,
    article_scope,
    hang_circled,
    hang_num,
    ho_text,
    normalize_article,
    paragraph_in_article as paragraph_in_article,
    requested_ho as requested_ho,
)
from .statute.edition import (
    CTX,
    DRF,
    KST,
    NoKey,
    _CACHE_TTL,
    _drf_source,
    _en_versions,
    _get,
    _oc,
    _ttl_cache,
    _versions,
    as_of_or_today,
    jo6,
    name_notes,
    today,
    today_date,
    upcoming,
    version,
    version_row,
)
from .statute.text import (
    APPENDIX_MAX,
    _APPENDIX_RE,
    _ARTICLE_CHANGE_NOTE,
    _article_body_with_scope,
    _eflaw,
    _full_units,
    _jo,
    _law_payload,
    _raw_units,
    _structured_units,
    _units,
    appendix,
    article,
    article_en,
    evidence_excerpt,
    evidence_version,
    toc,
    toc_outline,
)
from .statute.links import (
    _DEF_RE,
    _phrase_defs,
    _three_tier,
    _three_tier_rows,
    links,
    tiers,
)
from .statute.addenda import (
    _ADDENDA_HEADING,
    _ADDENDA_ITEM,
    _ADDENDA_OWNER,
    _ADDENDA_SECTION_TITLE,
    _AMENDMENT_START,
    _OMITTED_ARTICLES,
    _addenda_text,
    _amendment_mentions_article,
    _fetch_law_articles_with_addenda,
    _foreign_amendment_excerpt,
    _own_article_addenda,
    addenda,
    addenda_for_event,
    edition_addenda,
    history,
)
from .statute.find import (
    _DEFAULT_LAWS,
    _FIND_CACHE,
    _FIND_CONCEPTS,
    _FIND_EXTRA_LAWS,
    _body_score,
    _fetch_law_articles,
    _matching_ho_excerpt,
    find_article,
)


_LAW_CACHES = (_versions, _three_tier, _jo, _eflaw, _raw_units, _full_units, _phrase_defs, _en_versions)

lawsource.configure(_drf_source, lawsource.SystemClock("KOREAN_TAX_MCP_TODAY"))
