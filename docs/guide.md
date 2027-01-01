# korean-tax-mcp 사용 안내

[README](https://github.com/UpstageAI/korean-tax-mcp/blob/main/README.md) · [도구 전체 표](https://github.com/UpstageAI/korean-tax-mcp/blob/main/docs/tools.md) · [English](https://github.com/UpstageAI/korean-tax-mcp/blob/main/docs/guide-en.md)

## 작동 방식

```mermaid
flowchart LR
  Q["AI의 질문 — 한국어 또는 영어(lang=en)<br/>법령·조문·기준일·사실관계"]
  Q --> N["처음 보이는 도구 5개<br/>find_tool로 찾기·필요한 묶음만 켜기<br/>HTTP 새 규약은 시작 설정으로 켬"]
  N --> A["조문<br/>기준일 시행본·위임 조문<br/>부칙·별표·행정규칙"]
  N --> B["해석·판례<br/>질의회신·판례·심판례<br/>기본통칙·집행기준"]
  N --> C["그 해 기준<br/>세목별 기준일 묶음<br/>시기 규칙표"]
  N --> D["요건 안내 17개<br/>세액공제·감면·소득 종류별<br/>1주택·가업상속·부가 면세·조세범"]
  N --> E["이전가격<br/>산출방법·기능위험 분석<br/>보고서 목차·결정례·OECD 지침"]
  N --> F["외국 기업·주재원<br/>조세조약 96개국·제한세율<br/>거주자 3단계·국내사업장(PE)"]
  N --> G["대조·검증<br/>진술·보기·인용을<br/>원문과 비교"]
  A -.-> S1[("법제처 Open API")]
  B -.-> S2[("국세법령정보시스템")]
  B -.->|심판원 재결례| S1
  C -.-> S1
  C -.-> S2
  F -.-> S2
  G -.-> S1
  D -.-> S3[("내장 자료<br/>시행본·부칙으로 대조한 규칙표")]
  E -.-> S3
  F -.-> S3
  A --> R["결과<br/>원문·시행일·문서번호·링크<br/>요건표·판정·한계"]
  B --> R
  C --> R
  D --> R
  E --> R
  F --> R
  G --> R
  R --> K["korean-tax-calc-mcp<br/>세액 계산·법정서식 엑셀"]
  R --> H["korean-report-hwpx<br/>검토서 HWPX"]
```

## 작동 방식 자세히 — 7단계 설명

1. **조문** — `law_article`에 법령명·조문과 기준일(`as_of`)을 넣어 조문을 조회합니다. 기준일을 안 주면 오늘 기준입니다.
   - 위임 조문(법→시행령→시행규칙)은 `with_delegation=True`로 함께 받습니다.
   - 본문 속 조건 구절(‘경우에만’, ‘준용된다’ 등)은 ‘읽기 주의’로 발췌해 붙입니다. 긴 조문을 줄여 보여 줄 때는 생략된 부분의 발췌를 우선 남깁니다.
   - 부칙: `law_article`에 `as_of`와 `with_addenda=True`를 주면 같은 시행본의 부칙과 그 조문의 적용례를 함께 줍니다. 여러 개정의 부칙을 비교할 때는 `article_addenda`를 씁니다.
   - 세율표·내용연수표 같은 별표는 '별표 1'처럼 번호를 넣으면 그 시행본의 별표 원문을, '별표'만 넣으면 별표 목록을 돌려줍니다. 법령에 없는 이름(외국환거래규정·국세청 고시 같은 행정규칙)은 행정규칙으로 조회합니다.
   - 어느 시행본의 어디까지를 확인했는지는 결과에 함께 나오는 칸(`확인 범위`·`반환 범위` 등)을 보세요.
2. **해석·판례** — 국세법령정보시스템에서 질의회신·판례·심판례·기본통칙·집행기준을 문서번호·링크로 찾고 본문 전문을 엽니다. 쟁점이 여러 개인 질문은 쟁점마다 따로 검색합니다(`search_rulings_by_issue`). 조세심판원 재결례는 법제처 특별행정심판재결례에서 가져오며(`search_tribunal_decisions`·`get_tribunal_decision`, `LAW_OC` 필요), 취득세·재산세 같은 지방세 질의면 같은 호출에 덧붙입니다. 같은 쟁점의 납세자 승·패 결정을 나란히 보거나(`compare_outcomes`), 내 사실관계와 비교할 수 있습니다(`compare_with_case`). 불복 경로와 청구 마감일은 `tax_appeal_path`에 처분(또는 불복 결정) 통지를 받은 날과 기준일을 넣으면 경로마다 근거 조문·마지막 날·상태(‘기한 내’·‘기한 지남’ 등)로 안내합니다(국세 심판청구·과세전적부심사, 지방세 이의신청 접수처, 주말과 2026·2027년 공휴일 자동 반영). 마감일을 확정하지 못한 경우의 판단과 이유는 결과의 상태·사유 칸에 나옵니다.
3. **그 해 기준** — 세목별 기준일(사업연도 말일, 양도일 등)의 조문·통칙·해석을 모으고 현행과 바뀐 점을 표시합니다(`research_issue`). 조문을 가져오지 못해도 그 사유와 함께 확보한 통칙·해석·판례를 돌려줍니다. 손익 귀속·공급시기 같은 시기 규칙은 `timing_rules` 표(169건)로 먼저 봅니다.
4. **요건 안내** — 과세연도·행위일에 따라 요건이 달라지는 제도는 그 해 시행본과 부칙으로 대조한 요건을 항목별로 돌려줍니다. 연구·인력개발비 세액공제(`rnd_credit_requirements_guide`, 2016–2026), 고용증대·통합고용(`employment_credit_requirements_guide`, 2018–2026), 중소기업 조세지원(`sme_tax_incentives_guide`), 소득 종류별 7개(근로·이자·배당·사업·연금·기타·퇴직 — `wage_income_guide` 등, 2016–2026), 1세대 1주택(`one_house_exemption_guide`), 가업상속(`family_business_succession_guide`), 부가 면세·영세율(`vat_exempt_zero_rate_guide`), 명의신탁(`nominee_trust_guide`), 조세범 처벌(`tax_crime_guide`)·범칙조사 절차(`tax_crime_procedure_guide`), 세무조사 절차(`tax_audit_procedure_check`)가 있습니다. 세액공제 쪽은 직원·비용 목록을 주면 항목마다 대상 여부를 판정합니다. 확인하지 못한 부분은 결과의 '한계'에 적습니다.
5. **이전가격** — 국외특수관계인 거래에 어느 규정이 적용되는지와 정상가격 산출방법(`transfer_pricing_guide`), 기능·자산·위험 분석(`transfer_pricing_far`), 개별기업보고서 목차 24개 항목(`transfer_pricing_report`), 쟁점 10개의 결정례(`transfer_pricing_cases` — 비교대상 기능 유사성·독립성 포함), 비교대상 후보별 기능 유사성 AI 권고(`tp_comparability_review` — 품목·거래단계·마케팅 등 판례 신호마다 판정·근거 문장과 근거 층(법령·통칙·OECD 지침·국세청 실무 안내서·판례)을 붙여 포함·사람 확인·제외 후보로 권고, 사람은 승인·수정), OECD 이전가격지침 문단(`oecd_tp_guidelines`)을 조회합니다. 비교대상 선정 기준값은 성격(법정·통칙·관행)·출처·기준일과 함께 계산 MCP 입력 형식으로 넘겨 줍니다. 정상가격을 산출하거나 거래가격이 정상가격인지 판정하지는 않습니다.
6. **조약·거주자·국내사업장** — 조세조약 96개국의 조문(국·영문)과 배당·이자·사용료 제한세율을 주고, 거주자·비거주자를 3단계 규칙으로 판정합니다(`residency_check`). 국내사업장(고정사업장)은 `permanent_establishment_guide`로 법인세법 제94조·소득세법 제120조 요소별 판정(2016–2026)을 돌려줍니다.
7. **대조·검증** — 진술을 원문과 글자 단위로 비교해 다른 숫자·단서를 표시하고(`verify_statement`·`judge_options`), 초안 속 문서번호·조문이 실제로 있는지 확인합니다(`verify_citations`).
   - `judge_options`: 진술 여러 개를 조문과 한 번에 대조합니다. 기본 모드에서 `check_options=True`나 평가용 인자 `selected_answer`를 주면 보기마다 원문과 대조한 판정이 붙고, 원문 근거가 서로 엇갈리면 두 근거를 `상반 근거`로 함께 보이고 ‘판단 불가’로 둡니다. `mode="evidence"`는 판정 없이 보기마다 원문 근거를 모아 줍니다.
   - `verify_citations`는 같은 번호의 후보를 인용 날짜로 구별합니다. 조문에는 `as_of`를, 불복·기한·송달 등 절차 조문에는 `procedure_as_of`를 따로 지정할 수 있습니다.
     후보가 하나이고 등록일만 있으면 인용일이 등록일보다 뒤일 때 ‘날짜 불일치’, 앞선 해면 ‘후보 확인 불가’, 같은 해 등록일까지는 번호만 ‘확인’합니다.
   - 경정청구의 사유 구분과 마감일은 `correction_claim_deadline`으로 판정합니다.

질문 예를 더 들면:

- "법인세법 제52조를 인용한 최근 질의회신·판례 보여줘" → `rulings_by_article`
- "2019 사업연도 기준으로 법인세법 제52조 관련 조문·통칙·해석 정리해줘" → `research_issue`
- "'경조금은 건당 10만원까지 증빙 없이 손금'이라는 말, 2026 시행령 제41조 원문과 맞아?" → `verify_statement`
- "2021년에 입사한 31세 직원, 군 복무 2년 — 고용증대 세액공제에서 청년으로 보나?" → `employment_credit_requirements_guide`
- "통합고용세액공제 2025년 개정, 언제 계약한 직원부터 적용되는지 부칙 보여줘" → `article_addenda`
- "2024년 12월 31일 기준 법인세법 제52조와 같은 시행본의 부칙을 함께 보여줘" → `law_article`(`as_of`, `with_addenda=True`)
- "2023년 귀속 종합소득세를 더 낸 것 같아. 경정청구는 언제까지 할 수 있어?" → `correction_claim_deadline`
- "세무조사 사전통지를 조사 시작 10일 전에 받았는데 절차상 문제 없어?" → `tax_audit_procedure_check`

## 세 서버를 함께 쓰는 흐름

```mermaid
flowchart LR
  U["세금 질문<br/>한국어·영어"] --> L["korean-tax-mcp<br/>근거: 조문·해석·조약·요건·PE"]
  U --> F["find_tool<br/>korean-tax-calc-mcp"]
  F -->|맞는 계산 도구| C
  F -.->|계산 도구 없음 → 조문 호출값| L
  L -->|"요건 충족 금액·조약 제한세율"| C["korean-tax-calc-mcp<br/>계산·세무조정·법정서식"]
  C -.->|"결과의 조문 확인 안내"| L
  C --> X["검토용 엑셀"]
  L --> H["korean-report-hwpx<br/>검토서·보고서 HWPX"]
  C --> H
```

[korean-tax-calc-mcp](https://github.com/UpstageAI/korean-tax-calc-mcp)는 여기서 찾은 조문·해석을 근거로 세액·한도·판정을 코드로 계산하고, 요약 시트가 붙은 법정서식 엑셀(법인세 별지 서식, 부가가치세 신고서, 원천징수이행상황신고서 등)까지 만듭니다. [korean-report-hwpx](https://github.com/UpstageAI/korean-report-hwpx)는 결과를 기관 서식의 한글(HWPX) 검토서·보고서로 만듭니다. 같이 두면 **근거 찾기 → 계산 → 서식**이 한 대화에서 이어집니다. 조문·판례만 쓰려면 이 서버 하나만 넣어도 됩니다.

## 외국 기업·주재원·한국 자회사

한국 자회사를 둔 외국 모회사, 외국 거래처에 대가를 지급하는 한국 회사, 한국에서 일하는 주재원, 그리고 이들을 돕는 실무자가 묻는 국경 간 쟁점을 다룹니다. 모든 도구는 `lang="en"`으로 영어 결과를 돌려줍니다.

| 질문 | 도구 |
|---|---|
| 나(또는 파견 직원)는 한국 거주자인가? 조약상 tie-break로는 어느 나라 거주자인가? | `residency_check`(규칙, 키 불필요) → 서술형 검토는 `residency_report` |
| 외국법인·비거주자에게 국내사업장(고정사업장)이 있는가? | `permanent_establishment_guide`(법인세법 제94조·제94조의2, 소득세법 제120조, 2016–2026 연도별) → 조약의 고정사업장 조항은 `tax_treaty` |
| 외국에 세운 법인이 내국법인인가, 해외로 나가는 지급이 국내원천소득인가, 명의와 실질이 다를 때 누구에게 귀속되는가? | `corporate_residence_guide`(법인세법 제2조, 2018년까지 제1조) → `domestic_source_income_guide`(법인세법 제93조·소득세법 제119조) → `substance_attribution_guide`(국세기본법 제14조·국제조세조정에 관한 법률 제3조, 2020년까지 제2조의2) |
| 한국–X국 조세조약의 거주자·사업소득·고정사업장 조항은? | `tax_treaty` — 96개국, 영문 정본이 있으면 영문 |
| X국에 지급하는 배당·이자·사용료의 조약 제한세율, 지방소득세 포함 여부는? | `treaty_withholding_rates` — 세율별 근거 문장, 지분 요건, 고정사업장·특수관계·원천 규칙·혜택 배제 조항 |
| 외국법인에 지급하는 사용료(특허·노하우·상표·저작권·소프트웨어)를 몇 %로 원천징수하고 어떤 절차를 밟는가? | `royalty_withholding_guide` — 소득 구분 → 국내원천 → 세율 → 절차 → 세금부담 약정 → 이전가격 순서의 요소별 판정과 0·10·15·20% 결정 경로 → 세액은 계산 MCP `nonresident_withholding` |
| 외국법인에 지급하는 이자를 몇 %로 원천징수하고, 신청서·지급 시점·순액 약정은 어떻게 보는가? | `interest_withholding_guide` — 소득 구분(지급보증수수료는 이자 아님) → 국내원천 → 세율(14·20%) → 조약 제한세율·지방소득세 → 실질귀속자·신청서(지급 전·3년)·지급 시점(미지급·원본 전입) → 세금부담 약정 → 과소자본·정상이자율, 계산 MCP 인자 |
| 특수관계 거래에 적용되는 이전가격 규정과 산출방법, 개별기업보고서 작성은? | `transfer_pricing_guide`·`transfer_pricing_far`·`transfer_pricing_report`·`transfer_pricing_cases`·`oecd_tp_guidelines`·`tp_comparability_review` → 국내 비교기업 후보·프로필 비교·정상가격 범위는 계산 MCP `kr_comparable_candidates`·`kr_comparable_profile_compare`·`tp_comparable_screen`·`arm_length_range` |
| 외국인 근로자 단일세율, 국외근로 비과세, 배당·이자 원천징수, 외국 사업자 대상 용역의 영세율 | `wage_income_guide`·`dividend_income_guide`·`interest_income_guide`·`vat_exempt_zero_rate_guide` |
| 국세청 책자(해외진출기업 세무 가이드북, 외국법인 및 외국인투자기업 납세안내, 외국인 연말정산)는 뭐라고 하나? | `search_nts_publications` |
| 이 국제거래 쟁점에 국세청은 어떻게 해석했나? | `search_tax_rulings`(`tax="국조"`) → `get_tax_ruling` |

질문 예:

- "한국 자회사가 미국 모회사에 주는 사용료의 조약 제한세율을 조문과 함께 알려 주고, 지방소득세가 따로 붙는지도 알려줘(lang=en)."
- "미국 시민권자가 서울 자회사에 2년간 파견되고 미국 집은 그대로 둬. 2026년 한국 거주자인지, 한미 조약 tie-break는 어떻게 되는지 알려줘."
- "국세청 발간책자에서 2026 해외진출기업 세무 가이드북이 해외 자회사 보고에 대해 뭐라고 하는지 찾아줘."

금액 — 비거주자 지급액 원천징수(`nonresident_withholding`), 국외사업자 용역 대리납부(`vat_reverse_charge`), 파견 인건비 재청구(`expat_cost_recharge`), 외국자회사 수입배당금(`foreign_subsidiary_dividend`), 외국인 근로자 단일세율(`foreign_worker_flat_tax`), 외국인 기술자 감면(`foreign_expert_income_reduction`), 외국법인 지점세(`branch_profits_tax`), 비거주자 양도소득 원천징수(`nonresident_capital_gains_withholding`)·상속·증여(`nonresident_inheritance_gift`), 국외전출세(`emigration_exit_tax`), 외국납부세액공제·특정외국법인(CFC) — 은 짝 서버 [korean-tax-calc-mcp](https://github.com/UpstageAI/korean-tax-calc-mcp)가 계산합니다. 실제 호출과 결과를 담은 영문 사례: [사례 페이지](https://upstageai.github.io/korean-tax-mcp/use-cases/).

## 영어로 쓰기 (lang="en")

모든 도구가 `lang="en"`을 받습니다. 필드 이름과 표시값이 영어로 바뀌고(`doc_no`, `summary`, `effective_date` …), 조세조약은 영문 정본, 법령은 한국법제연구원 영문 번역(법적 효력 없음, 국문 우선 — `LAW_OC`에 영문법령 사용 승인 필요)을 돌려줍니다. 해석·판례·통칙 원문은 한국어뿐이라 기본은 한국어 원문과 `host_ai_translate` 안내를 함께 주어 사용자 AI가 번역하게 하고(Upstage로 전송 없음), `UPSTAGE_API_KEY`가 있으면 제목·요지를 Solar가 번역합니다(원문은 `*_ko`에 보존). 도구 설명 첫 줄은 모두 영어로 시작합니다.

영어로 이렇게 물으면 됩니다: *"Find recent NTS rulings on deemed interest for loans to related parties (lang=en)"*, *"Show the dividend article of the Korea–US tax treaty in English."*

## 에이전트에 붙일 때 (개발자용)

- 도구 이름은 영어이고, 도구 설명은 모두 영어 한 줄로 시작한 뒤 한국어 설명이 이어집니다. 질문 → 도구 표는 [llms.txt](https://github.com/UpstageAI/korean-tax-mcp/blob/main/llms.txt)에 있습니다.
- Anthropic의 BM25 도구 검색(`tool_search_tool_bm25_20251119`)으로 에이전트를 만들면 한글 검색어가 맞지 않습니다(2026-11-14 확인 — 설명에 그대로 있는 한국어 낱말로 찾아도 0건, 영어는 찾음). 영어 키워드로 찾거나(도구 설명이 영어로 시작) 한국어 용어도 맞는 정규식 도구 검색(`tool_search_tool_regex_20251119`)을 쓰세요.

## 함께 쓰면 좋은 지침 (시스템 프롬프트 5줄)

AI가 도구를 언제 부르고, 도구의 답을 언제 믿을지 정해 주는 다섯 줄입니다. 서버 안내문(instructions)에도 같은 규칙이 들어 있지만, 클라이언트에 따라 안내문을 약하게 반영하거나 읽지 않습니다. 아래를 시스템 프롬프트에 넣으면 더 잘 지킵니다(Claude Desktop 프로젝트 지침, Claude Code의 `CLAUDE.md`, 그 밖의 맞춤 지침).

```text
세금 질문에 답할 때 korean-tax-mcp와 korean-tax-calc-mcp를 이렇게 쓴다.
1. 숫자 하나, 판단 하나마다 쓸 수 있는 도구가 있는지 먼저 찾는다. 이름을 모르면 find_tool(korean-tax-calc-mcp)로 찾고, 귀속·공급시기는 timing_rules를 먼저 본다.
2. 도구가 있으면 손으로 풀기 전에 도구부터 부른다.
3. 도구의 답과 내 계산이 다르면 바로 고르지 않는다. 입력을 다시 확인하고, 차이를 가르는 조문을 law_article로 열어 요건을 사실관계에 하나씩 맞춰 본다.
4. 조문에서 도구가 틀렸다는 근거를 못 찾으면 도구의 답을 따른다. 다른 값을 쓰면 그 이유(입력 오류 또는 조문 번호)를 한 줄 적는다.
5. 답이 두 개 나오면(안분 전후, 전체와 과세분 등) 질문이 묻는 하나만 답한다.
```

## 작성 주체(Solar Pro 4·Claude·Codex)와 검토(Codex·Claude)·평가 방법

**작성 주체(정확한 고지)**

- 코드 작성: 처음 판(0.1.0~0.6.0)은 Anthropic Claude와 함께 짰고, 0.7.0~0.12.16(2026년 10~11월)은 Upstage Solar Pro 4(Solar Code CLI)가 기능 뼈대를 짜고 Claude가 고치고 시험했습니다. 그 뒤로는 Claude와 OpenAI Codex가 도구 추가·고침·정리를 씁니다.
- Solar Pro 4의 지금 쓰임: 코드를 짜지 않고 검증에 씁니다. 아래 평가에서 Solar Pro 4가 이 서버들의 도구만으로 세법 질문에 답하게 해, 도구가 근거를 제대로 주는지 봅니다. 선택 기능(`UPSTAGE_API_KEY`)으로는 사실관계 대조·승패 요약·영문 번역·거주자 판정 보고서를 씁니다.
- 코드 검토: 만든 AI와 다른 모델이 검토합니다. OpenAI Codex가 맡고, Codex가 만든 변경이거나 Codex를 쓸 수 없을 때는 만든 쪽과 다른 Claude 모델이 새 창에서 맡습니다. 2026년 12월에는 Google Antigravity도 검토했습니다. 2026년 11월까지는 Solar Pro 4 기반 PR 검토 도구 CodeSolar(서비스 종료)가 검토했습니다.
- 합치는 조건: 검토 통과와 전체 시험 통과. 동작을 바꾸지 않는 정리는 이전 판과 도구 출력을 견줘 다른 곳이 없어야 합칩니다.
- 정답·근거: 시험 정답과 결과의 근거는 법제처 법령 원문(시행본·부칙)과 국세청 해석·조세심판원 재결례 원문에서 가져옵니다.
- 버전별 변경 내용은 [CHANGELOG](https://github.com/UpstageAI/korean-tax-mcp/blob/main/CHANGELOG.md)에 있습니다.

**평가 방법:** Solar Pro 4가 이 MCP 서버들을 도구로 써서 세법 질문에 답하는 종합 평가는 `eval/` 폴더를 참고합니다. 도구 하나하나의 정확도는 `bench/`에서 측정합니다.

## 유의 사항

- 해석·판례는 회신·선고 당시 법 기준입니다. 적용 연도 조문(`law_article`의 `as_of`)과 대조하세요.
- 국세법령정보시스템 공개 조회를 1일 캐시, 0.5초 간격으로 사용합니다. 집행기준은 항목·쪽·링크까지만 제공합니다.
- 법제처·국세청 공개 서비스가 느리거나 점검 중이면 해당 도구가 오류를 돌려줍니다.
- 불복·세무조사 절차 안내는 도구에 정해 둔 시점까지의 시행본과 부칙으로 대조한 것입니다. 그 뒤 기준일은 법제처 연혁에 새 시행본이 없을 때만 같은 규칙으로 답하고 결과에 `연혁 재확인`을 붙입니다(`LAW_OC` 필요). 오늘보다 뒤의 기준일은 오늘 공포돼 있는 개정까지만 반영하며 `앞날 기준일` 한 줄로 알립니다(다음 해는 그 해 시행 개정의 원문 대조를 마친 경우만). 마감일이나 판정이 나오지 않으면 결과의 상태·사유 칸을 보고, 해당 날짜의 조문(`law_article`의 `as_of`)과 부칙을 직접 확인하세요.
- 시기 규칙표(`timing_rules`)는 표를 정리할 때 대조한 시행본 기준이며, 그 시행본은 결과의 `확인 시행본`에 적힙니다. 최근 개정이 걸리는 사안은 `law_article`로 조문을 확인하세요.
