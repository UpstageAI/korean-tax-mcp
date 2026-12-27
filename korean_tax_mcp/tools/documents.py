"""서식·발간책자·문서 검색·메모 작성 도구."""

from typing import Annotated, Literal

from pydantic import Field

from ..errors import err as _err, exception_error, input_error, localize_error_kind
from .. import _mask_oc, localdocs, ntis, tax_memo as _tax_memo
from ..server_runtime import bilingual


def tax_memo_guide(
    lang: Annotated[Literal["en", "ko"], Field(description="Language of the memo and of this guide — use the user's language. 'en' (default) | 'ko'. 메모와 안내문의 언어(사용자의 언어)")] = "en",
) -> dict:
    """Start here whenever the user wants a tax memo, opinion, review note or report as a Word file: tax_memo_guide + build_tax_memo produce a finished Word (.docx) tax memo file — use them instead of writing your own docx script or a generic document skill. This tool returns the logic line (fixed order of reasoning), the structure JSON schema, the optional blocks and an illustrative example of the shape (not of any real case); fill the structure, then call build_tax_memo, which saves the .docx in output_dir and returns its path.

    Keywords: memo, tax memo, opinion, report, review note, Word, docx, 메모, 세무 메모, 보고서, 검토 보고, 의견서, 워드.
    세무 메모·검토의견서의 따지는 순서(논리선), 구조 JSON 스키마, 모양을 보이는 예시를 돌려준다. 특정 거래의 쟁점 목록은 주지 않는다 — 쟁점은 요건 안내 도구, 계산기의 쟁점 목록, 사용자가 준 문서에서 가져온다.
    언제: 사용자가 세무 메모·의견서·검토 보고를 Word 문서로 원할 때 맨 먼저. AI가 즉흥으로 목차를 짜지 않고 이 순서를 따른다.
    순서: 머리(작성·일자·제목·범위) → 핵심 요약 3개(굵은 결론 한 문장 + 근거 + 각주) → 쟁점 → 결론 → 사실관계와 전제 → 검토(쟁점마다 근거 규정 → 적용 → 결론 + 인용; 소득·거래 구분 → 과세 여부·원천 → 세율 → 조약 → 절차 → 관련 세목 순서) → 사실관계별 결과 표(선택) → 계산 표 → 위험과 확인할 점(우선순위) → 다음 단계 → 각주(1차 자료, 원어 병기) → 작성 방법.
    선택 블록(필요할 때만): 머리의 수신·근거 자료·계산 파일 이름, 엑셀 대조 결과(workings_check — 엑셀을 함께 내면 메모를 쓰기 전에 엑셀을 먼저 끝낸다: 계산 근거 통합 문서는 직접 짜고 저장한 뒤 korean-tax-calc-mcp의 verify_workbook으로 금액 칸을 대조해 그 결과를 적는다. 법정서식 엑셀은 export_workbook), 결론 아래 숫자 표(경우 2~3개를 나란히, 권고하는 쪽 표시), 쟁점 안의 표, 기존 처리 검토 결과(이미 한 처리가 맞았는지 묻는 질문이면 필수: 판정 한 줄 + 발견 사항별 금액·위험도·조치), 조치 목록 표(번호·할 일·담당·기한), 한계와 미확인 사항, 주요 근거 목록.
    작업: 사실 수집 → 이 서버의 요건·조약·조문 도구와 korean-tax-calc-mcp 계산기 호출 → 구조 채움 → build_tax_memo → 경고 고침 → 다시 만듦. 도구 결과나 사용자가 준 사실에 없는 것은 단정하지 않고 전제나 확인할 점에 적는다.
    반환: {lang, guide(규칙 글), stages(쟁점 순서), priorities, schema, example_note, example(지어낸 사례로 모양만 보이는 구조 — 내용을 가져다 쓰지 않는다. 그대로 넣으면 경고 0건), optional_blocks(선택 블록의 쓰임과 모양), checks(점검 규칙 목록), next}. 읽기 전용, 외부 호출 없음.
    """
    try: return _tax_memo.guide(lang)
    except ValueError as e: return localize_error_kind(input_error(_mask_oc(str(e))), lang)


def build_tax_memo(
    structure: Annotated[dict | str, Field(description="Memo structure JSON (object or its string) following tax_memo_guide's schema: head, summary(3), question, short_answer, facts, analysis, decision_table?, calculation, risks, next_steps, footnotes, prepared_how; optional blocks key_figures, review, action_list, limitations, authorities, workings_check. tax_memo_guide의 schema를 따른 구조 JSON(객체 또는 그 문자열)")],
    output_dir: Annotated[str, Field(description="Folder to write the .docx into. Default '.' (the server's working folder; falls back to ~/korean-tax-mcp when that is not writable). 저장 폴더")] = ".",
    filename: Annotated[str | None, Field(description="File name (optional; '.docx' is added). Default: Tax_Memo_<subject>.docx, 국문은 세무메모_<제목>.docx")] = None,
    lang: Annotated[Literal["", "en", "ko"], Field(description="Memo language: 'en' | 'ko'. Empty = structure.lang, else detected from the subject. 메모 언어(비우면 structure.lang 또는 제목으로 판단)")] = "",
    check_only: Annotated[bool, Field(description="True = validate only, write no file. True면 점검만 하고 파일을 만들지 않음")] = False,
    target_pages: Annotated[int, Field(ge=0, le=50, description="Length the memo should fit in, in A4 pages. 0 = structure.target_pages, else the recommended 5. A warning names the longest blocks when the estimate is over. 목표 분량(A4 쪽). 0이면 structure.target_pages, 없으면 권고값 5쪽 — 어림 쪽수가 넘으면 가장 긴 블록을 짚어 경고")] = 0,
    english: Annotated[Literal["", "US", "GB"], Field(description="English memos only — spelling of the reader: 'US' (American) | 'GB' (British). Sets the Word proofing language (en-US | en-GB) so the reader's spelling is not underlined as an error. Empty = structure.english, else detected from the memo's own spelling, else US. 영문 메모 철자(미국식 'US'·영국식 'GB') — Word 교정 언어. 비우면 메모 글에 쓰인 철자로 판단")] = "",
    audience: Annotated[Literal["", "adviser", "owner", "both"], Field(description="Korean memos: adviser (세무사용) | owner (대표용 한 장) | both. With payment_review the default is both; without it, empty = ordinary memo")] = "",
    payment_review: Annotated[dict | str | None, Field(description="Optional: {payment_date, rows, payer_vat_exempt_business?}, same input as sponsorship_payment_guide — writes that review in two versions; structure needs only head. 협찬비 지급 검토 두 벌")] = None,
) -> dict:
    """Produces a finished Word (.docx) tax memo file — use this instead of writing your own docx script or a generic document skill. It validates the structure from tax_memo_guide against the logic line, saves the file in output_dir (default: the server's working folder, or ~/korean-tax-mcp when that folder is not writable) and returns the full path of the saved file in `path`, plus errors and warnings to fix; rebuild until there are no warnings. For any memo work call tax_memo_guide first.

    Keywords: memo, tax memo, opinion, report, Word, docx, 메모, 세무 메모, 보고서, 의견서, 워드.
    세무 메모 구조를 논리선에 대어 점검하고 Word(.docx)로 만든다.
    언제: tax_memo_guide의 구조를 도구 결과로 채운 뒤. 경고가 있으면 고쳐서 다시 호출한다(경고 0건이 될 때까지).
    점검: 머리 4칸, 요약 정확히 3개(결론 한 문장 + 근거 + 각주), 쟁점 1~2문장, 결론 = 답 + 조건, 답을 바꾸는 전제는 위험 항목과 연결, 쟁점 3개 이상·정해진 순서(stage), 쟁점마다 근거 규정·적용·결론과 조문·사건 번호 인용, 요약·결론의 금액이 계산 표에 있는지, 합계 = 구성 행의 합, 우선순위 값, 각주 id 일치(쓰인 것·정의된 것), 문단 길이, 군말, 작성 방법 문단. 선택 블록: 이미 한 처리가 맞았는지 묻는 질문이면 검토 결과 절, 결론 아래 숫자 표의 금액이 계산·검토에 있는지, 조치 목록 표의 항목마다 기한, 경우가 둘 이상이면 권고하는 쪽과 조건, 미확인으로 적은 것은 한계 절에도. 엑셀을 함께 내면(head.workings) 그 금액을 계산 도구와 대조한 결과(workings_check)가 있는지, 대조하지 않은 금액이 한계 절에 있는지, 불일치가 남았는지 — 이 도구는 엑셀을 열지 않고 호출자가 적은 결과만 본다. 분량: 어림 쪽수가 target_pages(기본 5쪽)를 넘으면 가장 긴 블록과 기준을 넘은 쟁점을 짚고, 쟁점 안의 표를 계산 표에 되풀이하면 알린다.
    결과물: A4(본문 10pt), 제목·머리 표, 번호 붙은 요약, 표(머리·합계 음영, 우선순위 색, 행이 쪽에서 갈라지지 않고 표가 쪽을 넘으면 머리 행 반복, 쪽의 약 20% 이하 표는 통째로 한 쪽에, 결론 아래 숫자 표는 5행부터 쪽 사이에서 나뉘되 합계 행은 앞뒤 행과 함께), 실제 Word 각주(읽는 순서 번호, 같은 출처는 처음 번호를 위첨자 글자로 다시 씀 — 그 번호는 각주로 이어지는 참조가 아님), 바닥글 안내와 쪽 번호. 한글 글꼴(맑은 고딕) 지정. 선택 블록은 넣었을 때만 찍힌다.
    반환: {path, ok, lang, errors, warnings, length(estimated_pages·target_pages·blocks — 어림값), english(영문 메모: Word 교정 언어 en-US·en-GB와 정한 근거), footnotes(각주 수), next}. errors(구조가 깨짐)가 있으면 파일을 만들지 않는다. warnings만 있으면 파일을 만들고 고칠 점을 돌려준다.
    두 벌: 국문 메모에 audience='both'를 주면 세무사용(지금의 메모)과 대표용 한 장(결론·금액·할 일·확인할 것 — 조문 없이, 항목의 plain을 씀)을 함께 만든다.
    payment_review를 주면 협찬비 지급 검토를 세무사용(행별 판정·근거 조문·금액·드러날 가능성 등급·질문 전부)과 대표용 한 장(결론·할 일·질문 — 조문 번호 없이)으로 만든다. 판정은 서버가 sponsorship_payment_guide를 다시 돌려 채우고 두 벌을 대조한다(반환 paths·대조). 등급은 세액 크기가 아니라 제출 자료끼리 맞춰 보면 드러날 가능성이다.
    이 도구만 파일을 쓴다(지정한 폴더에 .docx 하나, 같은 이름이면 덮어씀). 외부 호출 없음. 엑셀 계산 근거는 직접 짜고 저장한 뒤 korean-tax-calc-mcp의 verify_workbook으로 금액 칸을 대조한다(법정서식 엑셀이 필요하면 export_workbook) — 결과는 workings_check에 적으면 '작성 방법' 문단에 한 줄로 찍힌다.
    """
    try:
        result = _tax_memo.build(structure, output_dir, filename, lang, check_only, target_pages, english, audience, payment_review)
    except ValueError as e:
        result = input_error(_mask_oc(str(e)))
    except OSError as e:
        result = exception_error(e)
    return localize_error_kind(result, lang)


@bilingual
def search_nts_publications(
    query: Annotated[str, Field(description="찾을 내용. 예: '이전가격 정상가격 산출방법', '해외현지법인 명세서 제출', 'APA'")],
    n: Annotated[int, Field(description="결과 수 1~20", ge=1, le=20)] = 8,
) -> dict:
    """Full-text search inside NTS official guidebooks and reports (transfer pricing, APA reports, overseas business guides, filing guides). 국세청 발간책자 본문 검색.
    언제: 국세청이 공식 책자로 낸 실무 안내(이전가격·APA 연차보고서·해외진출기업 세무 가이드·신고 안내 등)의 설명이 필요할 때.
    반환: {결과: [{책자, 발간일, 분야, 담당, 발췌, 링크}]}. 책자 원문은 국세법령정보시스템 전자도서관에서.
    읽기 전용. 국세법령정보시스템 공개 조회(키 불필요), 같은 요청은 1일 캐시.
    """
    try: return {"결과": ntis.publications(query, n)}
    except Exception as e: return _err(e)


@bilingual
def search_local_documents(
    query: Annotated[str, Field(description="찾을 내용. 영어·한국어·문단 번호(예: '2.14', 'comparability analysis', '무형자산')")],
    k: Annotated[int, Field(description="결과 수 1~10", ge=1, le=10)] = 5,
) -> dict:
    """Search PDFs you downloaded yourself, page by page — e.g. the OECD Transfer Pricing Guidelines. 내 PC의 PDF(예: OECD 이전가격 지침) 쪽 단위 검색.
    언제: 저작권상 재배포할 수 없는 자료(OECD 지침 등)를 각자 받아 근거로 쓸 때. 문서는 이 패키지에 들어 있지 않음.
    설정: 환경변수 KOREAN_TAX_MCP_DOCS에 PDF 폴더 경로, PDF 읽기용 pypdf 필요(uvx --with pypdf korean-tax-mcp).
    반환: {결과: [{파일, 쪽, 점수, 발췌}], 색인}. 읽기 전용, 외부 호출 없음. 첫 호출 때 색인(파일이 크면 수십 초).
    """
    try: return localdocs.search(query, k)
    except Exception as e: return exception_error(e)


@bilingual
def search_forms(
    query: Annotated[str, Field(description="별표·서식 이름에 들어가는 말. 예: '소득금액변동통지서', '국제거래명세서', '기준내용연수', '상각률표'")],
    kind: Annotated[Literal["별표", "서식"] | None, Field(description="별표(세율표·내용연수표 등)만 또는 서식(신고서·명세서)만. 생략하면 둘 다")] = None,
    n: Annotated[int, Field(description="결과 수 1~20", ge=1, le=20)] = 10,
) -> dict:
    """Search statutory annexes (rate and useful-life tables) and official tax forms. 세법 별표·서식 검색.
    언제: 세율표·기준내용연수표·상각률표 같은 별표나, 신고서·명세서·통지서 서식을 찾을 때. 조문 본문은 law_article.
    반환: {결과: [{구분(별표/서식), 이름, 법령, 세법, 시행일, 내용(서식 안 글 600자), 링크}]}. 같은 서식은 최신 시행본만.
    읽기 전용. 국세법령정보시스템 공개 조회(키 불필요), 같은 요청은 1일 캐시.
    """
    try: return {"결과": ntis.forms(query, kind, n)}
    except Exception as e: return _err(e)
