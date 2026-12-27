"""'오늘'은 한국 날짜 한 곳(law.today·law.today_date)에서만 읽는다 — 다른 출처가 다시 생기면 실패한다."""
import ast
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from korean_tax_mcp import law

PKG = Path(law.__file__).parent
CLOCK = {"today", "now", "utcnow", "localtime", "gmtime", "ctime", "asctime"}       # 서버 시계로 날짜를 만드는 이름
KOREAN = ("law", "_law", "drf")                                                      # 한국 날짜 함수가 있는 모듈의 별칭


def _reads_clock(node):
    """time.time()·time()·time.time_ns() 호출 — 지금 시각을 숫자로 읽는 것."""
    if not isinstance(node, ast.Call):
        return False
    f = node.func
    return (f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else "") in ("time", "time_ns")


def _clock_calls(path):
    """소스에서 '오늘'을 만드는 곳 — 호출(date.today(), datetime.now(tz), now())뿐 아니라 함수를 넘기는 꼴(default_factory=date.today),
    time.strftime·time.asctime, fromtimestamp(time.time()), getattr(date, 'today')까지."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    allowed = set()
    edition = PKG / "lawcore" / "edition.py"
    uses_today = path == edition or (path.parent == edition.parent and any(
        isinstance(node, ast.ImportFrom) and node.level == 1 and node.module == "edition"
        and any(alias.name == "today" and alias.asname is None for alias in node.names)
        for node in tree.body))
    if path == edition:
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and node.name in ("today", "today_date"):
                allowed.update(id(n) for n in ast.walk(node))
    if path == PKG / "lawcore" / "source.py":
        for cls in tree.body:
            if isinstance(cls, ast.ClassDef) and cls.name == "SystemClock":
                for method in cls.body:
                    if isinstance(method, ast.FunctionDef) and method.name == "today":
                        allowed.update(id(n) for n in ast.walk(method))
    found = []

    def hit(node):
        found.append(f"{path.relative_to(PKG)}:{node.lineno} {ast.unparse(node)}")

    for node in ast.walk(tree):
        if id(node) in allowed:
            continue
        if isinstance(node, ast.Attribute):                 # 호출이든 참조든
            owner = ast.unparse(node.value).split(".")[-1]
            if node.attr in CLOCK and owner not in KOREAN:
                hit(node)
            elif node.attr == "strftime" and owner in ("time", "_time"):      # time.strftime은 지금 시각을 쓴다
                hit(node)
        elif isinstance(node, ast.Call):
            f = node.func
            if isinstance(f, ast.Name) and f.id in CLOCK - {"today"}:         # from datetime import … 뒤의 맨 이름 now()
                hit(node)
            elif isinstance(f, ast.Name) and f.id == "today" and not uses_today:
                hit(node)
            elif isinstance(f, ast.Name) and f.id == "getattr" and len(node.args) > 1 \
                    and isinstance(node.args[1], ast.Constant) and node.args[1].value in CLOCK:
                hit(node)
            elif isinstance(f, (ast.Attribute, ast.Name)) and (f.attr if isinstance(f, ast.Attribute) else f.id) in ("fromtimestamp", "utcfromtimestamp") \
                    and any(_reads_clock(n) for a in [*node.args, *(k.value for k in node.keywords)] for n in ast.walk(a)):
                hit(node)
    return found


def test_no_other_source_of_today():
    found = [hit for path in sorted(PKG.rglob("*.py")) for hit in _clock_calls(path)]
    assert found == [], "한국 날짜 함수(law.today·law.today_date)를 쓰세요: " + "; ".join(found)


def test_the_scanner_catches_the_shapes(tmp_path, monkeypatch):
    bad = ["a = date.today()", "b = datetime.now()", "c = datetime.now(tz)", "d = datetime.utcnow()", "e = time.localtime()", "f = now()",
           "g = time.strftime('%Y%m%d')", "h = time.asctime()", "i = date.fromtimestamp(time.time())", "i2 = datetime.utcfromtimestamp(time.time())", "i3 = date.fromtimestamp(time())",
           "i4 = datetime.fromtimestamp(timestamp=time.time())",
           "j = field(default_factory=date.today)", "_now = datetime.now", "k = getattr(date, 'today')()", "m = today()"]
    ok = ["ok = datetime.fromtimestamp(1.0)", "ok6 = datetime.fromtimestamp(obj.time)", "ok2 = time.time()", "ok3 = d.strftime('%Y%m%d')", "ok4 = _law.today()", "ok5 = law.today_date()"]
    monkeypatch.setattr(sys.modules[__name__], "PKG", tmp_path)
    p = tmp_path / "x.py"
    for line in bad:
        p.write_text(line + "\n", encoding="utf-8")
        assert _clock_calls(p), line
    p.write_text("\n".join(ok) + "\n", encoding="utf-8")
    assert _clock_calls(p) == []


def test_today_date_is_korean_date(law_today):
    law_today("20270101")
    assert law.today_date() == date(2027, 1, 1)
    law_today(None)
    assert law.today_date() == datetime.now(timezone(timedelta(hours=9))).date()


def test_callers_follow_korean_date(law_today, monkeypatch):
    from korean_tax_mcp import correction_claim as cc, ntis
    from korean_tax_mcp.residency import judgment
    law_today("20270101")       # 서버는 아직 2026.12.31.이어도 한국은 2027.1.1.
    assert judgment._today() == date(2027, 1, 1)
    r = cc.assess("종합소득세", date(2021, 12, 31), "기한 내", "과다 신고", increased_assessment=False, additional_holidays=[])
    assert r["기준일"] == "2027-01-01" and r["기한 경과"] is True          # 5년 말일 2026.12.31. — 한국 날짜 2027.1.1.이면 지남
    seen = []
    monkeypatch.setattr(ntis, "_latest", lambda *a: seen.append(list(a[3])[0]))
    getattr(ntis._standards, "__wrapped__", ntis._standards)("x")
    assert seen == [2028]
