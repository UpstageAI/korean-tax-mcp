"""'오늘'은 한국 날짜 한 곳(law.today·law.today_date)에서만 읽는다 — 다른 출처가 다시 생기면 실패한다."""
import ast
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from korean_tax_mcp import law

PKG = Path(law.__file__).parent
BANNED = {"today", "now", "utcnow", "localtime", "gmtime", "ctime", "fromtimestamp"}       # 서버 시계로 날짜를 만드는 호출


def _clock_calls(path):
    """소스에서 '오늘'을 만드는 호출 — date.today(), datetime.now(), datetime.now(tz), time.localtime() 같은 꼴."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    allowed = set()
    if path == PKG / "law.py":
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name in ("today", "today_date"):
                allowed |= {id(n) for n in ast.walk(node)}
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or id(node) in allowed:
            continue
        f = node.func
        name = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else None
        if name not in BANNED:
            continue
        owner = ast.unparse(f.value) if isinstance(f, ast.Attribute) else ""
        if name == "today" and owner.split(".")[-1] in ("law", "_law", "drf"):      # 한국 날짜 함수 자체
            continue
        if name == "today" and isinstance(f, ast.Name) and path == PKG / "law.py":      # law.py 안에서 자기 함수를 부르는 것
            continue
        if name == "fromtimestamp" and node.args:            # 주어진 시각을 바꾸는 것은 '오늘'이 아니다
            continue
        found.append(f"{path.relative_to(PKG)}:{node.lineno} {ast.unparse(node)}")
    return found


def test_no_other_source_of_today():
    found = [hit for path in sorted(PKG.rglob("*.py")) for hit in _clock_calls(path)]
    assert found == [], "한국 날짜 함수(law.today·law.today_date)를 쓰세요: " + "; ".join(found)


def test_the_scanner_catches_the_shapes(tmp_path):
    src = "from datetime import date, datetime\nimport time\n" \
          "a = date.today()\nb = datetime.now()\nc = datetime.now(tz)\nd = datetime.utcnow()\ne = time.localtime()\nf = now()\n" \
          "ok = datetime.fromtimestamp(1.0)\nok2 = time.time()\n"
    global PKG
    keep, PKG = PKG, tmp_path
    try:
        p = tmp_path / "x.py"
        p.write_text(src, encoding="utf-8")
        assert len(_clock_calls(p)) == 6
    finally:
        PKG = keep


def test_today_date_is_korean_date(monkeypatch):
    monkeypatch.setattr(law, "today", lambda: "20270101")
    assert law.today_date() == date(2027, 1, 1)
    monkeypatch.undo()
    assert law.today_date() == datetime.now(timezone(timedelta(hours=9))).date()


def test_callers_follow_korean_date(monkeypatch):
    from korean_tax_mcp import correction_claim as cc, ntis
    from korean_tax_mcp.residency import judgment
    monkeypatch.setattr(law, "today", lambda: "20270101")       # 서버는 아직 2026.12.31.이어도 한국은 2027.1.1.
    assert judgment._today() == date(2027, 1, 1)
    r = cc.assess("종합소득세", date(2026, 5, 31), "기한 내", "과다 신고", increased_assessment=False, additional_holidays=[])
    assert r["기한 경과"] is False
    seen = []
    monkeypatch.setattr(ntis, "_latest", lambda *a: seen.append(list(a[3])[0]))
    getattr(ntis._standards, "__wrapped__", ntis._standards)("x")
    assert seen == [2028]
