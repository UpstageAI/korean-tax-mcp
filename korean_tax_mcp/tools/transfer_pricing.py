"""이전가격·정상가격·OECD 지침 도구."""

from typing import Annotated, Literal

from pydantic import Field

from .. import (
    oecd_tpg as _oecd_tpg,
    tp_report as _tp_report,
    tp_review as _tp_review,
    transfer_pricing as _transfer_pricing,
)
from ..server_runtime import bilingual


@bilingual
def transfer_pricing_guide(
    transaction: Annotated[Literal["재화", "용역", "금전대차", "지급보증", "무형자산"], Field(description="거래 유형 — 재화(제품·상품 공급), 용역(경영관리·전산지원·파견 등), 금전대차(대여·차입), 지급보증, 무형자산(상표·기술 사용료 등)")],
    foreign_related: Annotated[bool, Field(description="거래 상대가 국외특수관계인인지(기본 True). False면 법인세법 제52조 대상이라고만 안내")] = True,
    exception: Annotated[Literal["무상이전·채무면제", "무수익자산", "출연금대납", "자본거래"] | None, Field(description="국제거래라도 법인세법 제52조를 적용하는 예외 유형(국조령 제4조)에 해당하면 지정 — 자산 무상 이전·채무 면제 / 수익 없는 자산 매입·현물출자·비용 부담 / 출연금 대신 부담 / 자본거래(증자·감자·합병 등)")] = None,
    facts: Annotated[dict | None, Field(description="사실관계(선택, 값은 true/false) — internal_comparable: 특수관계 없는 자와의 같은·유사 거래 가격이 있음 / buyer_resells: 구매자가 특수관계 없는 자에게 다시 판매(해외 판매법인) / seller_cost_known: 제조·판매·용역 제공 원가를 파악할 수 있음 / joint_profit: 양쪽이 함께 이익을 실현하고 공헌도를 나눌 수 있음")] = None,
    as_of: Annotated[str, Field(description="사안 기준일 YYYYMMDD(선택). 표는 2021.1.1. 이후 시행본 기준 — 그 전이면 '기준일 주의'로 알림")] = "",
    comparable: Annotated[dict | None, Field(description="비교대상 선정 기준을 분석대상에 맞출 때(선택, 재화·용역·무형자산) — role: '판매'|'제조'|'용역'(분석대상 기능, 생략하면 재화·무형자산은 판매·제조 공통, 용역은 용역) / limited_risk: 제한위험 기능 / tested_loss: 분석대상에 영업손실 연도 있음 / economic_crisis: 특수한 경제위기 상황 고려(시행령 제15조제7항 — crisis_exception을 켬). 값은 true/false")] = None,
) -> dict:
    """Transfer pricing guide — which rule applies to a related-party transaction, the arm's length methods with statutory basis, selection criteria and transaction-specific rules. It does not compute an arm's length price.

    정상가격 산출방법 안내 — 국외특수관계인 거래에 적용할 규정(국조법 정상가격 조정 / 법인세법 제52조), 쓸 수 있는 산출방법과 조문, 선택 기준, 적용 절차, 거래 유형별 특칙, 조정·소득처분.
    언제: 해외 자회사·모회사와의 공급가, 용역 대가, 대여 이자율, 지급보증 수수료, 사용료를 어떤 방법으로 정하고 무엇을 준비해야 하는지 볼 때.
    반환: {거래 유형, 적용 규정: {적용, 결론, 근거, 예외 유형?}, 산출방법: [{호, 방법, 정의, 맞는 상황, 필요 자료, 근거, 입력 사실?}], 먼저 볼 방법?, 순서, 비교가능 거래(뜻·분석요소·내부 비교가능 거래·이익률 자료의 한계·거래의 독립성(기본통칙 8-0…1, OECD 지침 3.24-3.26)·실질 지배 기준(시행령 제2조제2항)·사분위(기본통칙 8-15…1)), 비교대상 선정 기준?(재화·용역·무형자산 — 기준값마다 성격(법정·법정(준용)·통칙·관행(근거 약함, 바꿀 수 있음))·출처·기준일·근거 강도, 판례 신호(품목·거래단계·마케팅·연도별 판정 등)는 숫자가 아닌 확인 질문, 넘길 값: 계산 MCP tp_comparable_screen의 screens·quartile_method와 kr_comparable_profile_compare의 rules 입력 형식 그대로), 선택 기준, 적용 절차, 거래 유형 특칙, 조정·처분, 한계, 다음 단계, 계산 다음 단계(거래 유형별 계산 MCP 도구 — arm_length_range, 비교대상 탐색이 필요하면 kr_comparable_candidates → kr_comparable_profile_compare → tp_comparable_screen → arm_length_range, deemed_interest 등), 확인 시행본, 기준일 주의?, OECD 지침?}.
      exception을 주면 법인세법 제52조 적용과 소득처분(시행령 제106조)만 안내. foreign_related=False면 법인세법 제52조 대상이라고만 안내.
    정상가격을 산출하지 않고, 거래가격이 정상가격인지도 판정하지 않는다. '먼저 볼 방법'은 입력한 사실이 법 제8조제1항 각 호의 정의 문언에 맞는 방법일 뿐 — 가장 합리적인 방법은 시행령 제14조 기준으로 비교가능 거래 자료를 놓고 판단.
    읽기 전용. data/transfer_pricing.json 기반(2021·2026 시행본 대조), 외부 호출 없음. 원문은 law_article, 해석·결정례는 search_tax_rulings(tax='국조').
    """
    return _transfer_pricing.guide(transaction, foreign_related, exception, facts, as_of, comparable)


@bilingual
def transfer_pricing_report(
    section: Annotated[str, Field(description="목차 번호(선택). 'Ⅱ'(장 전체, '2'도 됨) 또는 'Ⅱ-7'('2-7'도 됨). 생략하면 24개 항목 전부")] = "",
    keyword: Annotated[str, Field(description="제목·작성방법·준비 자료에 들어 있는 말로 좁히기(선택). 예: '다년도', '차이 조정', '계약서'")] = "",
) -> dict:
    """Transfer pricing report outline following the Korean Local File form — per item: how to write it, facts to prepare, statutory basis, OECD guideline paragraphs, related decisions.

    정상가격 검토 보고서 뼈대 — 개별기업보고서(국조칙 별지 제13호) 목차 24개 항목별 작성방법, 준비할 사실·자료, 근거 조문, OECD 이전가격지침 문단, 쓸 도구, 관련 결정례 + 분석절차 아홉 단계(시행규칙 제7조).
    언제: 해외 자회사·모회사와의 거래에 대해 정상가격 검토 보고서나 개별기업보고서를 쓸 때 무엇을 어떤 순서로 채울지 정할 때.
    반환: {항목: [{번호, 장, 제목, 작성방법, 준비할 사실·자료, 근거, OECD 지침 문단?, 도구?, 관련 결정례?}], 전체건수, 분석절차, 제출 의무, 확인 시행본, 한계, 다음 단계}.
    목차와 작성방법은 서식 원문(2026.3.20. 시행본)을 옮긴 것. 정상가격을 산출하지 않고 거래가격이 정상가격인지 판정하지 않는다. 읽기 전용, 외부 호출 없음.
    """
    return _tp_report.outline(section, keyword)


@bilingual
def transfer_pricing_far(
    parties: Annotated[dict | None, Field(description="거래 당사자 {이름: {기능: [..], 자산: [..], 고유무형자산: true|false}} — 둘 이상. 기능 예: 설계·제조·조립·연구·개발·용역·구매·유통·마케팅·광고·운송·재무·관리. 생략하면 질문지를 돌려줌")] = None,
    risks: Annotated[list | None, Field(description="위험 목록 [{위험, 계약상(계약상 부담자 이름), 손익귀속(이익·손실이 실제 귀속된 쪽), 관리통제: [이름], 재정능력: [이름]}] — 위험 예: 시장위험·투자위험·재무위험·신용위험·재고위험")] = None,
    facts: Annotated[dict | None, Field(description="사실관계(값 true/false, 선택) — internal_comparable: 특수관계 없는 자와의 같은·유사 거래 가격 있음 / tested_resells_to_third_parties: 분석대상 당사자가 제3자에게 재판매 / tested_processing_or_manufacturing: 분석대상 당사자가 중요한 가공·제조 수행 / tested_bears_inventory: 분석대상 당사자가 재고 부담 / intermediate_goods_or_services: 중간재 거래 또는 용역 제공 / asset_intensive: 자산 집약적 활동 / both_unique_intangibles: 양쪽이 특수한 무형자산 형성에 관여")] = None,
    tested_party: Annotated[str, Field(description="분석대상 당사자로 보려는 쪽의 이름(선택) — 생략하면 도구가 고른 후보 기준")] = "",
) -> dict:
    """Functions-assets-risks analysis for a related-party transaction under the Korean rules — risk allocation steps, tested party candidate, method suitability and profit level indicators by statutory wording.

    기능·자산·위험 분석 — 거래 당사자의 사실관계를 시행규칙 제6조·제10조의 틀로 정리. 위험은 계약상 부담자 → 손익의 실제 귀속 → 관리·통제 기능과 재정적 능력 순으로 부담자를 정함(제10조).
    언제: 본사와 해외법인 중 누가 어떤 기능·위험을 지는지 정리해 분석대상 당사자, 산출방법, 이익 지표의 논거를 세울 때(개별기업보고서 Ⅱ-7·Ⅱ-8·Ⅱ-9).
    반환: {당사자별 기능·자산·위험, 위험 분석: [{위험, 부담자, 결론, 재배분?, 경로}], 분석대상 당사자: {후보, 이유, 근거, OECD 지침 문단}, 산출방법 적합성: [{방법, 적합성, 이유, 근거}], 거래순이익률 지표?, 쟁점?, 보고서 항목, 비교대상 선정, 계산 다음 단계, 근거, OECD 지침, 한계}(parties를 줄 때). parties 없이 부르면 {질문지(비교가능성 일곱 요소별), 위험 분석 순서, 입력 형식, 근거, OECD 지침 문단, 보고서 항목, 비교대상 선정, 계산 다음 단계}.
      비교대상 선정: 거래의 독립성(국조법 기본통칙 8-0…1 — 특수관계기업 간 거래 자료는 비교대상거래로 못 씀, OECD 지침 3.24-3.26), 실질 지배 기준(시행령 제2조제2항: 임원 절반·거래 의존 50%·자금 50%·지식재산 50% 등), 사분위(기본통칙 8-15…1: 위치 (n+2)/4·(3n+2)/4, 소수면 관례상 인접 두 값 평균), 기능 유사성 판례.
      계산 다음 단계: 계산 MCP kr_comparable_candidates → kr_comparable_profile_compare → tp_comparable_screen → arm_length_range.
    '문언상 맞음'은 시행규칙 제6조제2항의 적합성 평가 문언에 맞는다는 뜻일 뿐 — 가장 합리적인 방법은 시행령 제14조제1항 기준으로 판단. 입력한 사실이 맞는지, 정상가격인지는 판정하지 않는다. 읽기 전용, 외부 호출 없음.
    """
    return _tp_report.far(parties, risks, facts, tested_party)


@bilingual
def transfer_pricing_cases(
    issue: Annotated[str, Field(description="쟁점(선택, 일부만 써도 됨) — 입증책임·다년도 자료·비교대상 선정·비교대상 독립성·분석대상 당사자·차이 조정·판매·생산 자회사와의 거래·정상이자율·지급보증 수수료·용역 대가. 생략하면 전부")] = "",
    outcome: Annotated[Literal["납세자 승", "과세관청 승", "일부", "해석"] | None, Field(description="결과로 좁히기(선택) — '일부'는 쟁점·부문별로 판단이 갈린 사건")] = None,
) -> dict:
    """Transfer pricing decisions by issue — cases where the taxpayer prevailed and where the assessment was upheld, side by side, with points to reflect in a report.

    이전가격 쟁점별 결정례 — 쟁점 10개에 대해 납세자 주장이 받아들여진 사례, 과세관청 처분이 유지된 사례, 쟁점·부문별로 갈린 사례를 나란히, 보고서에 반영할 점과 함께.
    비교대상 선정(품목·거래단계·마케팅 기능 유사성, 정성 선정의 일관성)과 비교대상 독립성(특수관계기업 간 거래 자료, 거래·자금 의존, 임원 겸임) 사례를 따로 모았다.
    언제: 정상가격 검토 보고서에서 회사 논리를 세울 때 같은 쟁점에서 무엇이 통했고 무엇이 통하지 않았는지 확인할 때, 비교대상 후보를 넣고 뺄 근거를 찾을 때.
    반환: {쟁점: {이름: {설명, 사례: [{문서번호, id, 구분, 일자, 결과, 요지, 읽은 범위, 링크, 판단 위치?, 관련 문서?: [{문서번호, 일자, id, 비고, 링크}]}], 보고서에 반영할 점, 납세자 승, 과세관청 승, 일부}}, 쟁점 목록, 주의, 다음 단계, 계산 다음 단계, 확인일?}.
    요지는 국세법령정보시스템·조세심판원의 요지와 본문 판단 부분을 옮긴 것으로 모두 본문과 대조했다(2026-11-15·16) — '읽은 범위'가 '요지와 본문'인 질의회신·사전답변 3건은 본문에 회신문이 따로 없어 결론은 요지 기준. 심리불속행 판결(대법원 2024두64901)은 판단을 '관련 문서'의 원심·1심에서 읽는다. 인용 전에 get_tax_ruling(id)로 본문 확인. 상당수가 2020년 이전 구법 사안이라 현행 조문과 대조해야 한다.
    읽기 전용. data/tp_cases.json 기반(2026-11-12 검색, 2026-11-15·16 본문 대조), 외부 호출 없음.
    """
    return _tp_report.cases(issue, outcome or "")


@bilingual
def tp_comparability_review(
    tested: Annotated[dict, Field(description="분석대상 — role: 판매|제조|용역, function(선택): 기능 대분류 A 제조·B 유통·C 서비스·D 무형자산(비우면 role로 — 판매 B, 제조 A, 용역 C), limited_risk: true/false, products: 취급 품목(예: '침구청소기 단일 품목'), channel: 거래단계·채널(예: '국내 도매상에 1차 도매'), description: 기능·위험 설명, product_words(선택): {same: [같은 제품군 낱말], other: [다른 제품군 낱말]} — 업종 팩이 없는 품목을 도구가 같은 잣대로 판정, 숫자(선택, 비율은 0~1) advert: 광고선전비/매출, rnd: 연구개발비/매출, sales: 매출액, export: 수출 비중, inv: 재고/매출")],
    candidates: Annotated[list[dict], Field(description="비교대상 후보(최대 20개) — 계산 MCP kr_comparable_candidates의 후보_프로필 항목을 그대로 넣어도 됨(공시 숫자·매출 구성·업종코드를 도구가 규칙으로 읽음). 직접 적을 때는 [{name, description: 사업보고서 '사업의 개요'·감사보고서 회사 개요 원문, sales_lines: 매출 구성 행 이름 목록, 숫자(선택) advert, rnd, related_sales: 특수관계 매출 비중(÷ 매출), related_purchase: 특수관계 매입 비중(÷ 매출원가), related_amounts: 계산 MCP 프로필의 {매출액, 특수관계 매출, 특수관계 매입} 금액(원)(늘 숫자로 보여 주고, 특수관계 수익·비용 합산 ÷ 매출 25% 이상이면 사람 확인 — 선별은 기본 제외·되살릴 수 있음, 25%는 해외 통례이고 법령 기준 아님. 한쪽 50%는 실질 지배 신호로 표시), company_size(선택): 중소|중견|대|일반 — 상증법 정상거래비율 참고선(30%·중견 40%·중소 50%)에 씀, 모르면 빼기, sales, export, inv, production: 계산 MCP kr_comparable_candidates의 production(사업보고서 '원재료 및 생산설비'의 외주 문장·생산능력 원문 — 있으면 직접 제조 여부를 이것으로 먼저 봄), mix: 계산 MCP 프로필의 매출 구성 {product, merchandise, service, sw_license, platform_fee, coverage}, goods_merch_ratio: 계산 MCP 프로필의 재화 원가·재고 상품 비율 — mix나 goods_merch_ratio를 주면 기능 대분류(1층)를 숫자로 먼저 판정, industry_code: 계산 MCP 프로필의 DART 등록 업종코드 — 주면 품목(R1)을 원문 낱말과 교차 확인하고 엇갈리면 '업종코드 오등록 의심'으로 사람 확인, sales_channel: 계산 MCP 프로필의 sales_channel(사업보고서 판매조직·판매경로·주요 매출처 원문) — 거래단계(R2) 관련 문장과 근거 대조 원문에 더함}]. 결과의 후보별 '추가 정보 확인 필요'는 불명인 품목·거래단계·광고·연구개발 가운데 알면 권고가 바뀌는 것만. 계산 MCP kr_comparable_profile_compare 결과의 비율을 그대로 옮겨도 됨")],
    judgments: Annotated[dict | None, Field(description="사용자 AI가 채운 문장 신호 판정(host_ai 2단계) — 1단계 결과의 '판정 형식' 그대로 {판정: [{후보, 신호, 판정, 이유, 근거 문장, 확신도}]}. 주면 근거 문장을 원문과 대조하고 권고를 붙임")] = None,
    rules: Annotated[dict | None, Field(description="숫자 신호 기준값 바꾸기(선택) — advert_abs_tol, rnd_abs_tol, size_ratio, export_abs_tol, ratio_low, ratio_high(관행 기본값, 법령 숫자 아님), related_review(사용자 검토선, 기본값 없음 — 한쪽 비중에 적용, 안 주면 한쪽 50%를 실질 지배 신호로: 국조법 시행령 제2조제2항제3호 다목 준용), related_total_max(특수관계 수익·비용 합산 ÷ 매출 판정선, 기본 0.25 — 해외 통례(인도 판례: 특수관계 거래 필터 문턱 15% 또는 25%(비교대상 수에 따라) — 예: U.L. India v. Dy. CIT, ITAT 방갈로르, (2022) 96 ITR 191 수록, 판례 요약으로만 확인)이고 법령 기준 아님, null이면 끔)")] = None,
    decisions: Annotated[list[dict] | None, Field(description="사람이 제외로 확정한 후보와 사유(선택) — [{name, reason}]. 같은 사유가 남긴 후보 설명에도 있는지 대조(정성 선정 일관성)")] = None,
    facts: Annotated[dict | None, Field(description="사용자 AI가 후보 원문을 읽어 뽑은 사실(선택) — 결과의 '사실 요청' 형식 그대로 {사실: [{후보, 항목(거래단계|직접 제조|광고·마케팅 수행|연구개발·자체 브랜드|주된 품목), 값, 인용문}]}. 인용문이 그 후보 원문에 글자 그대로 있어야 받고(없으면 버림), 같음·다름은 도구 규칙이 정함. 거래단계는 판매 상대가 적힌 문장만(도소매업 같은 업종 표현은 받지 않음). 받을 때마다 값이 달라 '사실 갈림'이 된 후보는 사람이 확인한 사실과 함께 '저장분 바꿈': true를 주면 그 후보의 그 항목 저장분만 그것으로 바뀜. 분석대상 쪽은 거래단계·광고·마케팅 수행·연구개발·자체 브랜드만 받음(제조 여부·품목은 입력으로 정함). 특수관계 금액은 결과의 '특수관계 사실 요청' 형식으로 {후보, 항목(특수관계 매출 금액|특수관계 매입 금액|특수관계 그 밖의 거래), 값(인용문에 적힌 금액 숫자, 표에 그 줄이 없으면 '항목 없음', 원문이 문장으로 거래가 없다고 적었으면 '거래 없음 명시' — 그 문장이 든 원문 줄에 숫자가 하나도 없을 때만 받음), 단위(원|천원|만원|백만원|억원|십억원), 인용문, 단위 인용문('단위: 천원' 같은 표기 그대로), 이름(그 밖의 거래일 때 인용문에 적힌 거래 이름), 방향(그 밖의 거래일 때 수익|비용|모름)} — 인용문·금액 숫자·단위 표기가 그 후보의 특수관계 주석 원문에 글자 그대로 있어야 받고, 금액은 도구가 곱하고 더해 '선별에 넘길 특수관계 값'으로 냄(저장하지 않음). '거래 없음 명시'는 0으로 계산하고 인용문을 근거로 남기며 '항목 없음'은 0으로 보고 related_zero_basis에 '0으로 봄'으로 표시(주석에 미수수익 같은 경과 이자·수익 잔액이 있으면 그 밖의 손익은 0으로 보지 않음). 공시로 거래단계를 확인하지 못한 후보는 빼지 않고 '회사에 확인할 것'으로 표시. 그 밖의 손익 거래(외주비·지급수수료·로열티·임차료·이자 등)는 방향별로 더해 related_party_other_income·related_party_other_expense·related_party_other(방향 모름)로 넘기고 선별이 합산에 넣음 — 잔액·자금·자산 거래(차입·대여·채권·채무·보증금·자산 취득·처분·배당 지급·출자)는 받지 않음")] = None,
    repeat: Annotated[int, Field(description="같은 후보를 따로 판정할 횟수(기본 1, 최대 3 — Solar 판정일 때만). 권고를 정하는 신호는 규칙이 정해 회차가 달라도 권고는 같고, 모델이 판정하는 참고 신호가 회차마다 갈린 것을 '갈린 신호'로 적음(다수결 아님). 모델 호출이 그만큼 늘어남", ge=1, le=3)] = 1,
) -> dict:
    """Comparability review of transfer pricing comparables — the tool extracts facts from the source text and disclosed figures and decides each core signal (products, trade level, marketing, R&D, related-party share, size, segments, inventory) by rule, so the same input gives the same result; AI judges only reference signals. It recommends include / human review / exclude with the deciding case law. People approve or amend.

    이전가격 비교대상 후보의 기능 유사성 AI 권고 — 후보마다 판례 신호(R1 품목, R2 거래단계·채널, R3 마케팅, R4 연구개발·무형자산, R5 특수관계 거래 비중, R7 규모, R8 수출 비중, R12 사업부문 혼재, R14 재고 비율)를 판정하고, 판정마다 이유·근거 원문 문장·확신도·판례·볼 포인트를 붙여 포함 / 사람 확인 / 제외 후보로 권고한다. 사람은 승인·수정만 한다.
    언제: 계산 MCP kr_comparable_candidates·kr_comparable_profile_compare로 후보를 모은 뒤, 어느 후보를 남기고 뺄지 판례 근거와 함께 정리할 때. 정상가격 검토 보고서의 정성 선정 단계.
    업종 팩: 품목(R1)은 분석대상 품목에 맞는 업종 팩(지금 화장품·컴퓨터)의 같은/다른 제품군 낱말로 도구가 먼저 판정 — 같은 제품군 낱말만 있으면 가까움, 같은 제품군 낱말 없이 다른 제품군 낱말만 있으면 다름, 섞이면 정하지 않음. 팩이 없는 품목은 tested.product_words {same: [같은 제품군 낱말], other: [다른 제품군 낱말]}를 넣으면 그 낱말로 판정하고, 없으면 일반 규칙 — tested.products의 제품군 낱말을 후보 공시의 품목 서술(매출 구성 품목 이름·사업 목적 문장)과 대조해 구체 낱말이 있으면 가까움, 넓은 낱말(기계·장비 등)만 같으면 가까움(확신도 낮음), 용도가 다르거나 같은 묶음의 다른 낱말뿐이거나 낱말이 없으면 불명(사람 확인 — 낱말이 없다는 것만으로 다르다고 하지 않음), 매출 구성에 분석대상 낱말이 없는 품목이 매출의 절반 이상이어도 불명(비중 표시) — 일반 규칙은 다름을 내지 않음. 걸린 낱말·문장과 '일치 수준'을 함께 냄. 쓴 팩은 결과 '업종 팩'.
    판정: 숫자 신호는 양쪽 숫자가 있으면 도구가 기준값(관행 기본값, rules로 바꿈)으로 판정. 권고를 정하는 문장 신호(품목·거래단계·마케팅·연구개발)와 사업부문 혼재는 도구가 원문 낱말·공시 숫자에서 뽑은 사실에 규칙을 적용해 정하고 모델에 묻지 않음 — 후보별 '사실'(값·출처)과 '사실 엇갈림'을 함께 냄. 거래단계(R2)는 제조 여부가 다르면 다름이고, 판매 상대(도매·소매)는 도구가 문장으로 정하지 않아 facts로 받은 사실이 없으면 불명으로 두고 관련 문장을 보여 줌. 규칙이 못 정한 신호는 불명으로 두며, 사용자 쪽 판정을 judgments로 넣으면 그것을 쓰고 판정 주체를 표시. 참고 신호(수출·위험·계약·전략)는 Solar 설정이 있으면 Solar, 없으면 사용자 AI(mode='host_ai' — 1단계에서 판정할 신호·원문·형식을 받고, 판정을 judgments로 넣어 다시 부름).
    사실 받기: 문장을 읽어야 알 수 있는 사실(거래단계, 직접 제조, 광고·마케팅 수행, 연구개발·자체 브랜드, 주된 품목)은 결과의 '사실 요청'(후보별 뽑을 항목과 관련 문장)을 보고 사용자 AI가 값과 인용문으로 뽑아 facts로 넣는다. 도구는 인용문이 그 후보 원문에 글자 그대로 있는지 대조해 없으면 그 사실을 버리고('버린 사실'), 통과한 사실만 규칙에 넣어 같음·다름을 정한다. 받은 사실은 저장해 같은 원문에 다시 쓰고, 받을 때마다 값이 다르면 '사실 갈림'으로 인용문과 함께 보여 주고 쓰지 않는다. 거래단계는 후보와 분석대상(후보 이름 자리에 '분석대상') 양쪽 사실이 있어야 비교한다. 도구 낱말 규칙이 읽은 것(직접 제조·광고·연구개발)과 모델이 읽은 사실이 다르면 어느 쪽도 쓰지 않고 '사실 엇갈림'에 둘 다 보여 준다.
    검증: AI가 낸 근거 문장을 입력 원문(후보 설명·매출 구성, 분석대상 입력 칸)과 대조 — 원문 문장에 주어를 붙이거나 줄여 옮긴 인용은 판정을 두고 확신도만 낮추고('일부 일치'), 새로 쓴 문장·질문 문장·다른 후보 문장이면 판정을 '불명'으로 낮추고 'AI 원래 판정'에 모델 판정을 남긴다. 권고는 깔때기 규칙(2026-11-19) — 1층: 후보 기능 대분류(매출 구성, 없으면 원가·재고의 상품 비율; 제조는 직접·위탁 브랜드를 나눠 표시)가 분석대상과 다르면 제외 후보이고 문장 판정을 묻지 않음, 대분류를 못 정하면 사람 확인. 2층: 숫자 차이(광고·특수관계 거래 비중·규모·재고)는 사람 확인 — 특수관계 거래 비중은 매출·매입 중 높은 쪽이 50% 이상(국조법 시행령 제2조제2항제3호 다목 준용)일 때만이고, 비중만으로는 특수관계가 아님(2009두24122). 법령·판례상 비교대상의 특수관계 거래 비중 숫자 기준은 없어 후보마다 비중 숫자와 상증법 정상거래비율 참고선(목적이 다른 증여의제 규정 — 표시만)을 '특수관계 거래 비중'에 붙임. 핵심 신호(품목·거래단계·마케팅·연구개발) 둘 이상이 다르면 제외 후보(대법원 2012두23341, 수원고법 2023누16871, 2024두54065), 하나면 사람 확인, 불명이 3개 이상이면 사람 확인. 수출·사업부문·위험·계약·전략 차이는 제외·사람 확인 사유가 아니라 보고서에 차이와 조정 여부를 적을 것.
    반환: {입력, 신호 설명, 기준값, mode, 판정 주체, 집계, 후보별 권고: [{후보, 권고, 이유, 확신도, 특수관계 거래 비중: {특수관계 매출 비중, 특수관계 매입 비중, 합산 기준: {기준, 합산, 매출 쪽, 비용 쪽, 방향 모름, 빠진 갈래, 해당}, 의존 신호(실질 지배 신호), 참고선, 안내}, 깔때기: {층, 결과, 사유, 대분류, 대분류 근거, 세부}, 신호: [{신호, 이름, 판정, 이유, 근거 문장?, 원문 확인?, AI 원래 판정?, 확신도?, 판정 주체, 조정 가능, 판례?, 볼 포인트?}], 사람이 볼 것}], 묶음 검사(표본 수·정성 선정 일관성·연도), 승인 안내, 계산 다음 단계, 주의, AI 생성 표시?, 못 한 검사?, 분석요소 대응?, 근거 확인?, 판정 방식?, 업종 팩?, 사실 요청?}. host_ai 1단계는 {판정할 신호, 숫자 판정(도구), 후보 원문, 판정 형식, 판단 안내}.
    정상가격이나 비교가능성을 확정하지 않는다. 판례는 transfer_pricing_cases와 같은 본문 대조분. Solar 설정 시 후보 설명이 Solar로 전송된다(온프렘 Solar면 망 밖으로 나가지 않음).
    """
    if repeat > 1 and judgments is None and facts is None:
        return _tp_review.review_repeat(tested, candidates, rules, decisions, repeat)
    r = _tp_review.review(tested, candidates, judgments, rules, decisions, facts)
    if repeat > 1 and "error" not in r:                    # judgments·facts를 넣은 호출은 반복하지 않음 — 조용히 무시하지 않고 알림
        r["판정 반복"] = {"횟수": 1, "안내": "repeat는 Solar가 판정할 때만 씀 — judgments·facts(사용자 쪽 판정·사실)를 넣은 호출은 한 번만 판정함"}
    return r


@bilingual
def oecd_tp_guidelines(
    paragraph: Annotated[str, Field(description="문단 번호나 범위. 예: '2.14', '3.55-3.62', '1.36, 2.2'. 한 번에 12개까지 전문")] = "",
    keyword: Annotated[str, Field(description="찾을 말 — 영어 표현(예: 'limited risk distributor', 'working capital adjustment') 또는 한국어 용어(비교가능성·사분위·판매법인·분석대상당사자·저부가가치·지급보증·손실·다년도 등). 띄어 쓴 낱말은 모두 들어 있어야 함")] = "",
    chapter: Annotated[int | None, Field(description="장 번호 1~10(선택). keyword와 함께 주면 그 장 안에서만 찾고, 혼자 주면 그 장의 절 목록", ge=1, le=10)] = None,
    crosswalk: Annotated[str, Field(description="국조법령 조문·주제로 대응 문단 찾기. 예: '시행령 제15조', '정상가격 범위', '금전대차'. '전체'면 대응표 전부")] = "",
    n: Annotated[int, Field(description="keyword 검색 결과 수(기본 6)", ge=1, le=20)] = 6,
) -> dict:
    """OECD Transfer Pricing Guidelines 2022 — paragraph text by number, keyword search, chapter outline, and a crosswalk to the Korean statute.

    OECD 이전가격지침(2022) 문단 조회·검색·국조법령 대응표. 본문 제1장~제10장 문단 1,391개(영문 원문, 쪽 번호·절 제목 포함).
    언제: 국조법령에 규정이 없거나 해석이 갈리는 대목(분석 대상 당사자 선정, 판매법인의 기능·위험, 정상가격 범위 안의 지점, 손실 비교대상, 다년도 자료, 시장 침투 전략 등)에서 정상가격 논거를 세울 때.
    쓰는 법: crosswalk로 조문에 대응하는 문단 범위를 찾고 → paragraph로 전문을 읽는다. 조문을 모르면 keyword로 찾는다. 아무것도 안 주면 장 목록.
    반환: {문단 수, 결과: [{문단, 장, 절, 쪽, 본문}], 더 있음?, 없는 문단?, 출처, 지위, 주의}(paragraph). keyword → {전체건수, 결과: [{문단, 장, 절, 쪽, 발췌}], 검색어, 다음 단계?} / chapter → {장, 제목, 한국어, 절: [{절, 시작 문단, 쪽}]} / crosswalk → {대응표: [{주제, 국내, 문단, 핵심?}], 전체건수} / 인자 없음 → {장}. 모두 출처·주의 포함, chapter 밖은 지위도.
    지위: 지침은 국내에서 법적 효력이 있는 규정이 아니다(대법원 2012두1969) — 국조법령과 다르면 국조법령이 우선하고, 지침은 해석·논거 자료로 쓴다.
    읽기 전용, 외부 호출 없음. 출처: OECD (2022), OECD Transfer Pricing Guidelines for Multinational Enterprises and Tax Administrations 2022, https://doi.org/10.1787/0e655865-en (PDF 추출문 — 인용 전에 쪽 번호로 원문 확인, 부속서는 없음).
    """
    if paragraph:
        return _oecd_tpg.lookup(paragraph)
    if keyword:
        return _oecd_tpg.search(keyword, chapter, n)
    if crosswalk:
        return _oecd_tpg.crosswalk("" if crosswalk.strip() == "전체" else crosswalk)
    if chapter:
        return _oecd_tpg.sections(chapter)
    return _oecd_tpg.chapters()
