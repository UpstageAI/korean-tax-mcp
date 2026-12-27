"""진술·보기·인용 검증 도구."""

from typing import Annotated, Literal

from pydantic import Field

from ..errors import err as _err, input_error
from .. import _mask_oc, cite, law, option_check
from ..option_check import OptionReference
from ..server_runtime import LAW, bilingual


@bilingual
def verify_citations(
    text: Annotated[str, Field(description="보고서·의견서·답변 초안 (해석·판례 문서번호와 '법인세법 제52조' 같은 조문 인용이 들어간 글, 최대 2만 자)")],
    as_of: Annotated[str, Field(description="기준일 YYYYMMDD. 생략하면 오늘")] = "",
    procedure_as_of: Annotated[str, Field(description="불복·기간·송달 등 절차 조문의 기준일 YYYYMMDD. 생략하면 as_of")] = "",
) -> dict:
    """Check that cited rulings, decisions and statute articles actually exist. 인용 검증 — 초안의 문서번호·조문이 실제로 있는지 확인.
    언제: AI나 사람이 쓴 초안을 내보내기 전. 지어낸 문서번호·없는 조문을 걸러낸다.
    읽는 형식: 해석 번호(서면-2024-법규소득-2019 등), 판결문 표준 인용('대법원 2002. 9. 24. 선고 2001두489 판결', '88누3123'처럼 두 자리 연도 포함), 조심·국심 번호, 조문 인용의 항·호('제25조 제4항 제2호' — 그 항·호까지 확인).
    반환: {문서번호: [{인용, 결과(확인/주제 다름 의심 — 본문 대조 필요/국세청 DB 미확인/날짜 불일치/여러 건, 날짜 필요/후보 확인 불가), 문서번호?, 제목?, 일자?, 링크?, 비슷한 번호?, 인용 날짜?, 일자 기준?, 날짜 대조?, 후보?}], 조문: [{인용, 결과(확인/조문 없음/항 없음/호 없음/미검증/조회 실패/검증 범위 밖 법령…), 적용 시행일?, 기준일?, 기준일 구분?}], 형식 미인식?: [{인용, 결과, 이유}], 요약, 주의}.
    단일 후보에 등록일만 있으면 인용일이 등록일보다 뒤일 때 ‘날짜 불일치’, 앞선 해면 ‘후보 확인 불가’, 같은 해 등록일 당일이나 그 전이면 번호를 ‘확인’한다. 뒤의 두 경우에는 ‘날짜 대조 안 함(등록일만 있음)’을 표시한다. 번호가 맞아도 주제가 다르면 본문 대조를 안내한다.
    후보에는 문서번호·일자·일자 기준·제목·요지를 표시한다. 같은 번호가 여러 건이고 날짜로 구별할 수 없거나 문서번호 조회 중 연결이 실패하면 ‘후보 확인 불가’로 반환한다. 날짜를 생략한 복수 후보는 ‘여러 건, 날짜 필요’다.
    procedure_as_of는 국세기본법·지방세기본법의 불복·기한·송달 등 지정 조문에 적용한다. 나머지는 as_of로 확인한다. 두 종류가 섞이면 조문마다 기준일을 표시한다.
    번호를 못 읽은 판결 언급·법령명 없는 조문('같은 법 제5조')은 '형식 미인식'으로 세어 요약의 '확인 안 된 것'에 넣는다.
    '확인'은 존재만 뜻함 — 내용 일치는 get_tax_ruling·law_article 본문으로 확인. 읽기 전용. 조문 확인은 LAW_OC 필요.
    """
    try: ef = law.as_of_or_today(as_of)
    except ValueError as e: return input_error(_mask_oc(str(e)))
    try: procedure_day = law.as_of_or_today(procedure_as_of) if procedure_as_of else ""
    except ValueError as e: return input_error(_mask_oc(str(e)).replace("as_of", "procedure_as_of", 1))
    try:
        r = cite.verify(text[:20000], ef, procedure_day)
        if len(text) > 20000:
            r["생략"] = (r.get("생략", "") + " " if r.get("생략") else "") + f"2만 자를 넘는 뒷부분({len(text) - 20000:,}자)은 검증 안 함 — 나눠서 다시 검증"
        return r
    except Exception as e: return _err(e)


@bilingual
def verify_statement(
    statement: Annotated[str, Field(description="대조할 진술·한 문장·주장. 예: '관할 세무서장은 체납자가 2회 체납하고 체납액이 2천만원인 경우 사업의 정지 또는 허가등의 취소를 요구할 수 있다.'")],
    law_name: Annotated[str, Field(description=LAW)],
    article: Annotated[str, Field(description="조문 번호. '제112조' 또는 '제21조' 형식")],
    as_of: Annotated[str | int, Field(description="기준일 YYYYMMDD. 생략하면 오늘")] = "",
    paragraph: Annotated[str, Field(description="특정 항만 대조. '제2항'·'2' 등. 주면 그 항·하위 단위만 대조")] = "",
) -> dict:
    """Check one statement against the statute text word by word. 진술·주장을 조문 원문과 글자 수준에서 대조해 모순 신호(숫자·양태·반대말·시점)와 단서 누락을 돌려준다.

    언제: 초안의 주장이나 고객 진술이 특정 조문과 맞는지 확인할 때. 조문을 읽고도 놓치는 차이를 표로 보여 준다 — 법적 판단을 대신하지 않는다.
    반환: {법령, 조, 시행본, 판정('모순'|'구절 다름'|'차이 없음'|'판단 필요'), 근거:{위치, 원문}, 대조:[{종류,진술,조문}], 단서:[...], 겹침, 주의}.
    - 판정: 숫자·양태·반대말·시점 신호 하나라도 있으면 '모순', 신호는 없지만 진술과 원문 구절이 다르면 '구절 다름'(대조에 진술·조문 구절을 원문 그대로 — 같은 뜻인지는 직접 판단), 다른 구절도 없고 겹침 0.5 이상 '차이 없음', 겹침 0.5 미만 '판단 필요'.
    읽기 전용. 법제처 API 필요(LAW_OC). 조문 문구는 시행본 원문 그대로 — 지어내지 않는다.
    """
    return option_check.verify_statement(statement, law_name, article, as_of, paragraph)


@bilingual
def judge_options(
    statements: Annotated[list[str] | list[dict] | str, Field(description="보기·진술 문장들. 문자열 리스트(id는 보기 번호 순서(원문자 1~5번)), {'id','text'} 리스트(id 그대로), 또는 1~5번·ㄱ~ㄹ 번호가 든 문장 하나(자동 분리)")],
    law_name: Annotated[str, Field(description=LAW)] = "",
    articles: Annotated[list[str] | None, Field(description="자동 대조에 필요한 조문 1~5개. 원문 모드에서는 references 사용")] = None,
    as_of: Annotated[str | int, Field(description="기준일 YYYYMMDD. 원문 모드 필수, 자동 대조는 생략하면 오늘")] = "",
    also_decree: Annotated[bool | None, Field(description="True면 각 조의 law.links 하위 위임 조문 중 원문인용이 확인된 것(최대 3개)도 후보 조에 추가")] = None,
    check_options: Annotated[bool | None, Field(description="True면 보기별 원문 문장과 맞음·틀림·판단 불가를 추가")] = None,
    selected_answer: Annotated[str | None, Field(description="평가용(객관식 정답 확인) — 실무 대조에는 쓰지 않음. 모델이 고른 단일 보기의 id. 생략하면 최종 답 검증 없이 보기만 대조")] = None,
    answer_target: Annotated[Literal["correct", "incorrect"] | None, Field(description="평가용(객관식 정답 확인) — 실무 대조에는 쓰지 않음. 옳은 보기 선택은 correct(기본), 틀린 보기 선택은 incorrect")] = None,
    *,
    mode: Annotated[Literal["auto", "evidence"], Field(description="evidence는 진술별로 기준일에 시행 중인 조문 원문을 모으는 모드")] = "auto",
    references: Annotated[dict[str, list[OptionReference]] | None, Field(description="원문 모드의 보기 ID별 참조 목록. 각 참조는 law_name과 article(조, 선택적으로 항·호). 조문을 모르면 먼저 find_article로 찾으세요")] = None,
) -> dict:
    """Compare statements against 1 to 5 statute articles. 여러 진술을 조문 1~5개와 대조한다. 선택한 답을 확인하는 인자는 평가용이다.

    언제: 고객 진술이나 초안의 주장마다 근거가 되는 조와 문구 차이를 한 번에 확인할 때.
    원문 모드(mode="evidence"): as_of 및 보기 ID별 references를 입력한다. 각 참조는 {"law_name": 법령명, "article": 조·항·호} 형식.
    참조가 없거나 조회·범위 제한으로 원문을 확인하지 못한 보기는 '원문 미확인'으로 표시한다. 판정은 비워 둔다. 인용할 때에는 시행일과 원문의 단서를 확인한다.
    원문은 보기당 합계 12,000자(유니코드 코드 포인트)까지 제공한다. 남은 한도를 넘는 참조는 원문을 생략하고 '미확인 참조'에 사유 '잘림'을 표시한다.
    원문 모드에서는 law_name, articles, also_decree, check_options, selected_answer, answer_target 대신 references를 사용한다.
    입력: statements(문자열 리스트 → id 보기 번호 순서(원문자 1~5번), 5개 초과 시 1,2,3… / {'id','text'} 리스트 → id 그대로),
           law_name(정식 법령명), articles('제112조' 등 1~5개), as_of(기준일, 생략 시 오늘), also_decree(기본 False — True면 각 조의 하위 위임 조문 중 law.links에서 원문인용이 확인된 것 최대 3개도 후보 조에 추가).
    처리: law.version → law._full_units로 각 조 단위 수집 → claims.judge(보기마다 모든 후보 조에 compare 실행, 겹침 최대 조 채택, 동률이면 신호 있는 쪽).
    check_options=True 또는 selected_answer를 주면 각 보기의 원문 판정에 근거 문장과 맞음·틀림·판단 불가를 반환한다. 문장만으로 확인할 수 없으면 사유를 표시한다.
    평가용 selected_answer를 주면 answer_target 방향에 따라 단일 정답과의 일치·불일치·판단 불가를 최종 답 검증에 표시한다.
    보기 id 하나를 선택하는 형식이며, 기호만으로 조합의 정오를 추론하지 않는다.
    반환: {법령, 시행본, 후보조(실제 대조한 조 목록), 보기별:[{id, 조, 판정, 근거:{위치,원문}, 대조, 단서, 겹침, 사유?}],
           요약:{모순,구절 다름,차이 없음,판단 필요 — 각 id 목록}, 주의}.
    판정: 숫자·양태·반대말·시점 신호 있으면 '모순', 신호 없이 구절이 다르면 '구절 다름'(같은 뜻인지 직접 판단), 다른 구절 없고 겹침 0.5 이상 '차이 없음', 없으면 '판단 필요'.
          단, 준 조문과 겹침이 0.3 미만이면 신호가 있어도 '모순' 대신 '판단 필요'(사유: '겹침 낮음 — 다른 조문일 수 있음') — 준 조문과 무관한 보기에서 우연한 숫자·반대말 신호가 모순으로 나가는 것을 막음.
    읽기 전용. 법제처 API 필요(LAW_OC). 조문 문구는 시행본 원문 그대로 — 지어내지 않는다. '판단 필요'는 글자 대조 결과일 뿐 법적 판단이 아님 — 원문으로 확인.
    """
    return option_check.judge_options(statements, law_name, articles, as_of, also_decree, check_options, selected_answer, answer_target, mode=mode, references=references)
