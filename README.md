# korean-tax-mcp — Korea Tax Law MCP (한국 세법)

<!-- mcp-name: io.github.UpstageAI/korean-tax-mcp -->

[![PyPI](https://img.shields.io/pypi/v/korean-tax-mcp)](https://pypi.org/project/korean-tax-mcp/) [![MCP Registry](https://img.shields.io/badge/MCP%20Registry-korean--tax--mcp-blue)](https://registry.modelcontextprotocol.io/v0/servers?search=korean-tax-mcp) [![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://github.com/UpstageAI/korean-tax-mcp/blob/main/LICENSE) [![Built with Upstage Solar Pro 4](https://img.shields.io/badge/Built%20with-Upstage%20Solar%20Pro%204-7A3FF2)](https://www.upstage.ai/) · [English](https://github.com/UpstageAI/korean-tax-mcp/blob/main/README-EN.md)

세법 쟁점을 AI에 물으면 **그 시점에 시행 중이던 조문과 국세청 해석·판례·조세심판원 재결례를 문서번호·링크와 함께** 가져오는 MCP 서버입니다(전체 프로필의 업무 도구 77개 — 76개는 읽기 전용, `build_tax_memo`만 Word 파일 하나를 저장. 전체 목록에는 도구 찾기 `find_tool`(읽기 전용) 1개가 더해짐). 기준일 시행본·부칙·별표, 국세 기본통칙·집행기준, 조세조약 96개국과 제한세율, 거주자 3단계 판정과 국내사업장(PE) 판정, 이전가격, 과세연도별 요건 안내 17개(세액공제·감면·소득 종류별·1세대 1주택·가업상속·부가 면세·명의신탁·조세범)를 다룹니다. 모든 도구는 `lang="en"`으로 영어 결과를 돌려줍니다. 금액 계산과 법정서식은 짝 서버 [korean-tax-calc-mcp](https://github.com/UpstageAI/korean-tax-calc-mcp)가 맡습니다.

![데모: 사실관계 입력 → 쟁점별 법리(특수관계인·사택 제공 예외·부당행위계산) → 유사 심판례 → 한글(HWPX) 검토서 초안](https://raw.githubusercontent.com/UpstageAI/korean-tax-mcp/main/docs/demo.gif)

<sub>영상: Claude 앱(코워크) + 이 서버 + [korean-report-hwpx](https://github.com/UpstageAI/korean-report-hwpx). '대표이사 사택 제공' 사례(실제 심판례 조심2017부0367을 바탕으로 회사명·숫자만 바꾼 예시)로 요건별 법리를 따지고 유사 심판례를 붙여 검토서 초안까지 만듭니다(2026-11-08 공개).</sub>

> 세무 자문이 아닙니다. 결과는 근거·계산 과정을 보여 주는 참고 자료이며, 신고·불복 판단은 세무 전문가와 확인하세요. AI 생성 결과에는 표시가 붙습니다 — [면책·AI 고지 전문](#면책-및-ai-고지).

쓰다가 막히거나 필요한 기능이 있으면 [GitHub 이슈로 알려 주세요](https://github.com/UpstageAI/korean-tax-mcp/issues/new/choose)(개인정보·API 키는 넣지 마세요).

## 설치

```bash
claude mcp add korean-tax -- uvx korean-tax-mcp
```

```json
{
  "mcpServers": {
    "korean-tax": {
      "command": "uvx",
      "args": ["korean-tax-mcp"],
      "env": { "LAW_OC": "법제처 OC(선택)", "UPSTAGE_API_KEY": "Upstage 키(선택)" }
    },
    "korean-tax-calc": { "command": "uvx", "args": ["korean-tax-calc-mcp"] },
    "korean-report-hwpx": { "command": "uvx", "args": ["korean-report-hwpx"] }
  }
}
```

키 없이 대부분 동작합니다. 조문 조회와 조세심판원 재결례만 `LAW_OC`([open.law.go.kr](https://open.law.go.kr) 무료)가 필요합니다. 아래 두 줄(계산·공문서 짝 서버)은 선택입니다.

- 기본 연결 방식은 stdio입니다. HTTP로 띄우려면 `korean-tax-mcp --http`를 실행합니다(기본 `127.0.0.1:8000`, 경로 `/mcp`, `--host`·`--port`로 변경).
- 내 PC 밖 주소로 열 때는 `KOREAN_TAX_MCP_HTTP_TOKEN`과 `KOREAN_TAX_MCP_HTTP_HOSTS`를 반드시 설정합니다. HTTP 모드에서는 Word 파일 저장(`build_tax_memo`)을 쓸 수 없습니다.
- 처음 연결하면 조문(`find_article`·`law_article`)과 해석·판례(`search_tax_rulings`·`get_tax_ruling`) 도구, 그리고 도구 찾기(`find_tool`)만 보입니다. 다른 분야는 `find_tool(query="부칙")`으로 찾습니다. stdio와 HTTP 옛 규약에서는 `find_tool(group="history")`로 연 뒤 도구 목록을 새로 고치면 추가됩니다. HTTP 새 규약(2026-07-28)에서는 대화 중에 열 수 없으니 [시작 설정](#도구-묶음-필요한-묶음만-켜세요)으로 정하세요. 조문은 `as_of`에 기준일(YYYYMMDD)을 넣어 조회하세요.
- 처음부터 전체 목록이 필요하면 실행 인자에 `--tool-profile full`을 넣거나 `env`에 `"KOREAN_TAX_MCP_TOOL_PROFILE": "full"`을 넣고 다시 연결하세요.
- 묶음 이름은 `find_tool()` 결과에, 묶음을 연 뒤 보이는 도구는 `find_tool(group=...)` 결과에 나옵니다. 묶음을 열 수 없으면 그 이유가 오류 문구에 나옵니다.

### 도구 묶음: 필요한 묶음만 켜세요

도구 목록이 길수록 AI가 한 번에 읽을 내용이 늘어납니다. 처음 보이는 다섯 개로 시작하고, 필요한 묶음만 켜세요.

| 묶음 이름 | 들어 있는 도구 |
|---|---|
| `statutes` | 조문 조회·검색·시점별 조사 |
| `history` | 개정 연혁·부칙 적용례 |
| `rulings` | 판례·해석례·통칙·집행기준 |
| `procedure` | 불복·경정청구·세무조사·조세범 절차 |
| `local_tax` | 지방세 이의신청·심판례·취득세 중과·감면·주민세·법인지방소득세 |
| `income` | 소득 구분·과세 요건 |
| `property` | 주택 양도·가업승계·명의신탁 |
| `business` | 중소기업 감면·연구개발·고용 공제·부가가치세 |
| `international` | 국제조세·거주자·조세조약·원천징수 |
| `transfer_pricing` | 이전가격·정상가격·OECD 지침 |
| `verification` | 진술·인용 검증 |
| `documents` | 서식·발간책자·문서 검색·메모 작성 |

- **대화 중에 켜기**(stdio·HTTP 옛 규약): `find_tool(group="묶음 이름")`을 부르고 도구 목록을 새로 고칩니다. 켠 묶음은 처음 다섯 개에 차례로 더해지고, 그 연결에만 적용됩니다.
- **끄기**(stdio·HTTP 옛 규약): `find_tool(group="default")`가 처음 다섯 개로 되돌립니다. 묶음 하나만 따로 끌 수는 없으니, 되돌린 뒤 필요한 묶음을 다시 켜세요.
- **시작할 때 켜기**: 실행 인자 `--tool-profile`이나 `env`의 `KOREAN_TAX_MCP_TOOL_GROUPS`에 묶음 이름을 적습니다. 여럿이면 쉼표로 구분합니다.
- **HTTP 새 규약(2026-07-28)으로 붙을 때**: 요청 사이에 연결 상태가 남지 않아 대화 중에 묶음을 켤 수 없습니다. 처음에는 똑같이 다섯 개가 보이니, 더 필요하면 위의 시작 설정에 묶음 이름을 적어 서버를 띄우세요. `full`을 적으면 전체가 보입니다. 목록에 없는 도구도 `find_tool(query=...)`로 찾아 이름으로 부를 수 있습니다.
- **짝 서버와 함께 쓸 때**: korean-tax-calc-mcp는 묶음 이름이 다르고, 묶음이 쌓이지 않고 마지막에 켠 하나로 바뀝니다. 한 서버의 묶음 설정값을 다른 서버에 같이 넣지 마세요. 모르는 묶음 이름이 있으면 이 서버는 시작하지 않습니다.
- **도구 수 상한**: 두 서버를 모두 `full`로 켜면 도구가 256개를 넘습니다. Solar처럼 한 요청에 실을 수 있는 도구가 256개까지인 모델에서는 요청이 거절될 수 있으니 필요한 묶음만 켜세요.

아래 '도구 전체' 표의 묶음은 설명을 위한 분류라 여기의 묶음 이름과 다릅니다.

## 작동 방식

```mermaid
flowchart LR
  Q["AI의 질문 — 한국어 또는 영어(lang=en)<br/>법령·조문·기준일·사실관계"]
  Q --> A["조문<br/>기준일 시행본·위임 조문<br/>부칙·별표·행정규칙"]
  Q --> B["해석·판례<br/>질의회신·판례·심판례<br/>기본통칙·집행기준"]
  Q --> C["그 해 기준<br/>세목별 기준일 묶음<br/>시기 규칙표"]
  Q --> D["요건 안내 17개<br/>세액공제·감면·소득 종류별<br/>1주택·가업상속·부가 면세·조세범"]
  Q --> E["이전가격<br/>산출방법·기능위험 분석<br/>보고서 목차·결정례·OECD 지침"]
  Q --> F["외국 기업·주재원<br/>조세조약 96개국·제한세율<br/>거주자 3단계·국내사업장(PE)"]
  Q --> G["대조·검증<br/>진술·보기·인용을<br/>원문과 비교"]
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

판단과 결론은 사용자의 AI와 전문가 몫입니다. 이 서버는 근거를 가져옵니다.

## 이렇게 물어보세요

| 질문 | 도구 |
|---|---|
| "2023년 12월 31일 기준 법인세법 시행규칙 제43조 원문" | `law_article`(`as_of`) |
| "가지급금 인정이자와 업무무관 지급이자 손금불산입, 두 쟁점 해석·판례를 각각 찾아줘" | `search_rulings_by_issue` → `get_tax_ruling` |
| "취득세 감면 추징에 관한 조세심판원 재결례" | `search_tribunal_decisions` → `get_tribunal_decision` |
| "서울 취득세 고지서를 2026년 11월 3일에 받았어. 이의신청은 어디에, 언제까지 해?" | `tax_appeal_path`(`tax_system="지방세"`) |
| "조정대상지역에서 두 번째 집을 사면 취득세가 중과돼? 처음 집 사는 사람 감면은?" | `acquisition_surcharge_guide`, `local_tax_relief_guide` |
| "연구전담부서만 있는 회사, 2024년 대표이사 인건비도 연구·인력개발비 세액공제 대상이야?" | `rnd_credit_requirements_guide` |
| "미국 시민권자 대표이사, 작년 국내 체류 200일, 가족은 미국 — 거주자야?" | `residency_check` → `residency_report` |
| "미국 법인 직원이 한국 공장에서 7개월간 설비 설치 — 국내사업장이 생기나?" | `permanent_establishment_guide` → `tax_treaty` |
| "홍콩에 세운 법인인데 이사회도 대표도 서울에 있다 — 내국법인으로 과세되나?" | `corporate_residence_guide` → `substance_attribution_guide` |
| "해외 계좌와 페이퍼컴퍼니가 얽힌 사안 — 무엇부터 보고 어떤 신고가 빠졌나?" | `offshore_case_guide` |
| "해외 펀드를 거쳐 나가는 배당에 조약 제한세율을 써도 되나?" | `treaty_benefit_guide` → `treaty_withholding_rates` |
| "한국 자회사가 미국 모회사에 주는 사용료, 조약 제한세율과 조문" | `treaty_withholding_rates` |
| "지금까지 찾은 근거와 계산 결과로 세무 검토 메모(Word)를 써 줘" | `tax_memo_guide` → 조문·조약·계산 도구 → `build_tax_memo` |
| "미국 모회사에 주는 특허 사용료, 국내 미등록 특허인데 몇 %를 원천징수하나? 신청서는 언제까지 받아야 하나?" | `royalty_withholding_guide` → `treaty_withholding_rates` |
| "해외 모회사 차입금 이자, 신청서를 3년 전에 받았는데 제한세율 그대로 써도 되나? 미지급 이자도 지금 떼나?" | `interest_withholding_guide` → `treaty_withholding_rates` |
| "미국 판매법인에 제품을 공급하는데 정상가격 산출방법은 뭘 먼저 봐야 해? 결정례도" | `transfer_pricing_guide` → `transfer_pricing_cases` |

조문을 읽은 뒤에는 `law_article(with_delegation=True)`로 위임 하위법령을 확인하세요. `article_addenda`에 사건일(`event_date`)을 넣어 적용례·경과조치를 살핀 뒤, `rulings_by_article`로 그 조문의 해석·판례를 찾으세요.

**링크** — [English README](https://github.com/UpstageAI/korean-tax-mcp/blob/main/README-EN.md) · [사이트](https://upstageai.github.io/korean-tax-mcp/) · [영문 사례(외국 기업·주재원)](https://upstageai.github.io/korean-tax-mcp/use-cases/) · [llms.txt](https://github.com/UpstageAI/korean-tax-mcp/blob/main/llms.txt) · [CHANGELOG](https://github.com/UpstageAI/korean-tax-mcp/blob/main/CHANGELOG.md) · 짝 서버 [korean-tax-calc-mcp](https://github.com/UpstageAI/korean-tax-calc-mcp)(계산) · [korean-report-hwpx](https://github.com/UpstageAI/korean-report-hwpx)(공문서 HWPX)

---

<details>
<summary><b>작동 방식 자세히 — 7단계 설명</b></summary>

1. **조문** — `law_article`에 법령명·조문과 기준일(`as_of`)을 넣어 조문을 조회합니다. 기준일을 안 주면 오늘 기준입니다.
   - 위임 조문(법→시행령→시행규칙)은 `with_delegation=True`로 함께 받습니다.
   - 본문 속 조건 구절(‘경우에만’, ‘준용된다’ 등)은 ‘읽기 주의’로 발췌해 붙입니다. 긴 조문을 줄여 보여 줄 때는 생략된 부분의 발췌를 우선 남깁니다.
   - 부칙: `law_article`에 `as_of`와 `with_addenda=True`를 주면 같은 시행본의 부칙과 그 조문의 적용례를 함께 줍니다. 여러 개정의 부칙을 비교할 때는 `article_addenda`를 씁니다.
   - 세율표·내용연수표 같은 별표는 '별표 1'처럼 번호를 넣으면 그 시행본의 별표 원문을, '별표'만 넣으면 별표 목록을 돌려줍니다. 법령에 없는 이름(외국환거래규정·국세청 고시 같은 행정규칙)은 행정규칙으로 조회합니다.
   - 어느 시행본의 어디까지를 확인했는지는 결과에 함께 나오는 칸(`확인 범위`·`반환 범위` 등)을 보세요.
2. **해석·판례** — 국세법령정보시스템에서 질의회신·판례·심판례·기본통칙·집행기준을 문서번호·링크로 찾고 본문 전문을 엽니다. 쟁점이 여러 개인 질문은 쟁점마다 따로 검색합니다(`search_rulings_by_issue`). 조세심판원 재결례는 법제처 특별행정심판재결례에서 가져오며(`search_tribunal_decisions`·`get_tribunal_decision`, `LAW_OC` 필요), 취득세·재산세 같은 지방세 질의면 같은 호출에 덧붙입니다. 같은 쟁점의 납세자 승·패 결정을 나란히 보거나(`compare_outcomes`), 내 사실관계와 비교할 수 있습니다(`compare_with_case`). 불복 경로와 청구 마감일은 `tax_appeal_path`에 처분(또는 불복 결정) 통지를 받은 날과 기준일을 넣으면 경로마다 근거 조문·마지막 날·상태(‘기한 내’·‘기한 지남’ 등)로 안내합니다(국세 심판청구·과세전적부심사, 지방세 이의신청 접수처, 주말과 2026·2027년 공휴일 자동 반영). 마감일을 확정하지 못한 경우의 판단과 이유는 결과의 상태·사유 칸에 나옵니다.
3. **그 해 기준** — 세목별 기준일(사업연도 말일, 양도일 등)의 조문·통칙·해석을 모으고 현행과 바뀐 점을 표시합니다(`research_issue`). 조문을 가져오지 못해도 그 사유와 함께 확보한 통칙·해석·판례를 돌려줍니다. 손익 귀속·공급시기 같은 시기 규칙은 `timing_rules` 표(168건)로 먼저 봅니다.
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

</details>

<details>
<summary><b>세 서버를 함께 쓰는 흐름</b></summary>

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

</details>

<details>
<summary><b>외국 기업·주재원·한국 자회사</b></summary>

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

</details>

<details>
<summary><b>영어로 쓰기 (lang="en")</b></summary>

모든 도구가 `lang="en"`을 받습니다. 필드 이름과 표시값이 영어로 바뀌고(`doc_no`, `summary`, `effective_date` …), 조세조약은 영문 정본, 법령은 한국법제연구원 영문 번역(법적 효력 없음, 국문 우선 — `LAW_OC`에 영문법령 사용 승인 필요)을 돌려줍니다. 해석·판례·통칙 원문은 한국어뿐이라 기본은 한국어 원문과 `host_ai_translate` 안내를 함께 주어 사용자 AI가 번역하게 하고(Upstage로 전송 없음), `UPSTAGE_API_KEY`가 있으면 제목·요지를 Solar가 번역합니다(원문은 `*_ko`에 보존). 도구 설명 첫 줄은 모두 영어로 시작합니다.

영어로 이렇게 물으면 됩니다: *"Find recent NTS rulings on deemed interest for loans to related parties (lang=en)"*, *"Show the dividend article of the Korea–US tax treaty in English."*

</details>

<details>
<summary><b>에이전트에 붙일 때 (개발자용)</b></summary>

- 도구 이름은 영어이고, 도구 설명은 모두 영어 한 줄로 시작한 뒤 한국어 설명이 이어집니다. 질문 → 도구 표는 [llms.txt](https://github.com/UpstageAI/korean-tax-mcp/blob/main/llms.txt)에 있습니다.
- Anthropic의 BM25 도구 검색(`tool_search_tool_bm25_20251119`)으로 에이전트를 만들면 한글 검색어가 맞지 않습니다(2026-11-14 확인 — 설명에 그대로 있는 한국어 낱말로 찾아도 0건, 영어는 찾음). 영어 키워드로 찾거나(도구 설명이 영어로 시작) 한국어 용어도 맞는 정규식 도구 검색(`tool_search_tool_regex_20251119`)을 쓰세요.

</details>

<details>
<summary><b>도구 전체 (77개)</b></summary>

| 묶음 | 도구 | 하는 일 |
|---|---|---|
| 조문 (4) | `law_article` | 기준일 시행본 원문과 시행일, 위임 조문, 읽기 주의(조건 구절), `with_addenda=True`면 같은 시행본의 부칙과 적용례 |
| | `find_article` | 조문 번호를 모를 때 키워드로 찾기 |
| | `article_history` | 언제 바뀌었는지, 시행 예정 개정 |
| | `article_addenda` | 부칙 — 개정 조문이 언제·어느 소득분부터 적용되는지(시행일·적용례·경과조치) |
| 해석·판례 (10) | `search_tax_rulings` | 질의회신·판례·심판례 검색 |
| | `search_rulings_by_issue` | 쟁점이 여러 개인 질문을 쟁점별로 나눠 검색, 쟁점마다 정확도순 + 최근 문서 |
| | `get_tax_ruling` | 문서 본문 전문 |
| | `search_tribunal_decisions` | 조세심판원 재결례(특별행정심판재결례) 검색 — 국세·지방세, 사건번호('2023서9158')로도 |
| | `get_tribunal_decision` | 조세심판원 재결례 1건 본문 |
| | `tax_appeal_path` | 국세 불복 경로(고지 후 심판청구, 이의신청 후 심판청구, 경정청구 거부, 과세전적부심사)와 행정소송 전치, 지방세 최초 이의신청의 접수처와 90일 기한 — 통지 수령일과 기준일을 넣으면 경로별 근거 조문·마지막 날·상태, 주말과 2026·2027년 공휴일 자동 반영. 마감일을 확정하지 못하면 그 판단과 이유는 결과의 상태·사유 칸에 표시. `issues`에 쟁점 이름(`issue`)과 사실 기준일(`fact_date`, 선택)을 입력. 세목은 `local_tax_item`, 쟁점의 `tax` 또는 쟁점 이름에 표시. 세목과 쟁점이 함께 맞으면 두 이름과 사실별 증빙을, 고를 수 없으면 사유와 다음 조회를 안내. 원문 대조는 발췌가 수록되어 있고 사실 기준일이 그 시행본의 시행일과 조회 기준일 사이에 있는지 표시. 부칙 적용례·경과조치는 결과의 `article_addenda` 호출로 별도 확인 |
| | `rulings_by_article` | 특정 조문을 인용한 해석·판례 |
| | `basic_rules` | 국세 기본통칙 전문 |
| | `execution_standards` | 세법집행기준 항목·쪽·링크 |
| | `casebook_search` | 2025 세법해석 사례집(96건) |
| 그 해 기준 (2) | `research_issue` | 세목별 기준일의 조문·통칙·해석 묶음, 현행 대비 변경 — 조문 조회에 실패해도 사유와 나머지 근거를 돌려줌 |
| | `timing_rules` | 시기 규칙표 — 납세의무 성립·손익 귀속·소득별 수입시기·부가 공급시기 |
| 요건 안내·판정 (22) | `rnd_credit_requirements_guide` | 연구·인력개발비 세액공제 요건 안내 — 과세연도별 요건(전담부서등, 인건비 대상자, 주주인 임원 제외, 출연금 제외, 빼는 활동, 증거서류)과 직원·비용·위탁처별 판정(조특령 별표 6, 조특칙 제7조, 2016–2026) |
| | `employment_credit_requirements_guide` | 고용 세액공제 요건 안내 — 고용증대·통합고용의 과세연도별 요건(업종, 상시근로자·청년등 범위, 인원 계산, 사후관리, 창업감면과의 관계, 이월공제)과 직원별 판정(조특법 제29조의7·제29조의8, 조특령 제26조의7·제26조의8·제23조, 2018–2026) |
| | `sme_tax_incentives_guide` | 중소기업 조세지원 안내 — 창업중소기업 세액감면·창업벤처·특별세액감면·결손금 소급공제의 적용 여부, 감면율, 근거 조문(창업일·지역·업종 기준) |
| | `interest_income_guide` | 이자소득 요건 안내 — 지급일별 이자소득 범위, 비영업대금·대금업 구분, 저축성보험 비과세 요건, 분리과세·2천만원 기준, 원천징수세율(비실명 38→45%, 온라인투자연계 14% 2020년부터) (2016–2026) |
| | `dividend_income_guide` | 배당소득 요건 안내 — 지급일별 배당소득 범위·의제배당·인정배당, Gross-up 대상과 가산율(2024.1.1. 지급분부터 10%), 2천만원 기준, 원천징수세율, 수입시기, 배당세액공제 개요 (2016–2026) |
| | `wage_income_guide` | 근로소득 요건 안내 — 귀속연도·지급일별 비과세 근로소득 한도와 과세분(식대·자가운전·보육·출산지원금·야간근로·국외근로·직무발명), 일용근로자 판정, 외국인 단일세율 특례 (2016–2026) |
| | `business_income_guide` | 사업소득 요건 안내 — 과세기간별 사업소득 범위·비과세(1주택 9억→12억원 등), 주택임대 분리과세·간주임대료, 복식부기·간편장부, 성실신고확인, 기준·단순경비율 (2016–2026) |
| | `pension_income_guide` | 연금소득 요건 안내 — 수령일별 공적·사적연금 구분, 연금수령 요건(55세·5년·한도), 연금외수령 과세, 부득이한 인출, 분리과세 기준(1,200만→1,500만원), 원천징수세율, 비과세 연금 (2016–2026) |
| | `other_income_guide` | 기타소득 요건 안내 — 소득 구분·필요경비 의제율(80→70→60%, 수입시기 기준)·과세최저한·분리과세·원천징수세율·비과세 (2016–2026) |
| | `sponsorship_payment_guide` | 협찬비(현금)·국내에서 준 제품(시딩) 행 판정 — 받는 쪽(국내 개인·과세사업자·면세사업자·해외 개인·법인)별 원천징수 근거·증빙·부가가치세·계산 MCP에 넘길 값·확인할 질문 (2026–) |
| | `retirement_income_guide` | 퇴직소득 요건 안내 — 퇴직일별 범위, 현실적 퇴직·특례, 중간정산, 임원 한도(2012–2019 근무 3배·2020년부터 2배, 초과분 근로소득), 근속연수공제(2023 개정표)·환산급여공제, 과세이연 (2016–2026) |
| | `one_house_exemption_guide` | 1세대 1주택 비과세 요건 안내 — 양도일별 보유·거주기간, 조정대상지역 거주요건, 일시적 2주택 처분기한, 고가주택 기준(9억·12억원), 상속·동거봉양·혼인·농어촌주택 특례 판정(소득세법 제89조, 시행령 제152조의3·제154조–제156조, 2016–2026) |
| | `family_business_succession_guide` | 가업상속공제 요건 안내 — 상속개시일별 매출액 기준·공제 한도·피상속인·상속인 요건·사후관리와 추징·납부유예(2016–2026, 2027-07-01 이후 상속개시분은 경영기간 20년·한도·사후관리 기간처럼 법이 직접 정한 것만) |
| | `vat_exempt_zero_rate_guide` | 부가가치세 면세·영세율 판정 — 공급일 시행본으로 면세(제26조)·면세포기·영세율(제21조–제25조, 시행령 제33조 요건)·첨부서류(2016–2026) |
| | `nominee_trust_guide` | 명의신탁재산 증여의제(상증법 제45조의2) 안내 — 대상 재산, 조세회피목적 추정·반증, 명의개서 해태, 증여시기·평가기준일, 납세의무자(2019.1.1. 이후 실제소유자·명의자 물적납세의무, 2018 이전 취득 해태분 종전), 합산배제, 제척기간, 반복 과세 제한 판례, 법인 연계, 토지·건물은 부동산실명법 안내(2016.1.1. 이후 의제분) |
| | `tax_crime_guide` | 조세범 처벌법 요건 안내 — 행위일의 시행본으로 적용 조문, 구성요건, 법정형, 금액 기준(제3조제1항 단서, 특정범죄 가중처벌 제8조·제8조의2, 해외금융계좌 50억원), 고발·공소시효·양벌규정(2016.1.1. 이후 행위) |
| | `tax_crime_procedure_guide` | 조세범칙조사 절차 안내 — 대상 선정(의무 기준), 조세범칙조사심의위원회, 조사, 통고처분·고발·무혐의의 결정 주체와 근거, 즉시 고발·불이행 고발, 통고 기한, 공소시효 중단·정지(2016.1.1. 이후, 날짜별 시행본) |
| | `tax_audit_procedure_check` | 국세기본법 세무조사 절차 판정 — 중복조사, 사전통지, 연기신청, 조사기간·연장, 범위확대, 결과통지의 요건과 기준일 원문(사전통지는 2024.1.1., 나머지는 2026.7.1.부터 응답의 ‘확인 기준일’까지) |
| | `local_business_tax_guide` | 주민세 사업소분의 사업주, 종업원분의 급여 범위·면세점·중소기업 고용지원, 법인지방소득세 안분 신고를 기준일 원문으로 확인 |
| | `majority_shareholder_acquisition_guide` | 과점주주 간주취득 요건 — 취득일의 조문과 설립 시 제외, 지분 취득 구분, 계산 MCP에 넘길 사실 |
| | `acquisition_surcharge_guide` | 취득세 중과 판정 — 법인·다주택 주택(12%·8%), 조정대상지역 주택 무상취득, 대도시 법인, 과밀억제권역 본점·공장 신증설, 사치성재산과 동시 적용의 세율 식, 저가주택·일시적 2주택 예외와 추징(지방세법 제13조·제13조의2·제13조의3·제16조) |
| | `local_tax_relief_guide` | 지방세 감면 판정 — 생애최초 주택 구입 취득세 감면의 요건·한도(200만원, 소형주택·인구감소지역 주택 300만원)·추징, 최소납부·추징·중복 특례 배제 공통 규칙(지방세특례제한법 제36조의3·제177조의2·제178조·제180조) |
| 이전가격 (6) | `transfer_pricing_guide` | 정상가격 산출방법 안내 — 국외특수관계인 거래의 적용 규정(국조법·법인세법 제52조), 산출방법·선택 기준·거래 유형별 특칙, 비교대상 선정 기준(거래의 독립성·사분위 통칙, 특수관계 매출·매입 비중 신호(50% 사람 확인·상증법 참고선, 자동 제외 없음), 기준값의 성격·출처와 계산 MCP로 넘길 값) |
| | `transfer_pricing_far` | 기능·자산·위험 분석 — 위험 부담자 결정(시행규칙 제10조), 분석대상 당사자 후보, 산출방법 적합성·이익 지표(제6조) |
| | `transfer_pricing_report` | 정상가격 검토 보고서 뼈대 — 개별기업보고서(국조칙 별지 제13호) 목차 24개 항목별 작성방법·준비 자료·근거·OECD 지침 문단·결정례 |
| | `transfer_pricing_cases` | 이전가격 쟁점별 결정례 — 납세자 승·과세관청 승·일부 사례를 쟁점 10개별로 나란히(비교대상 선정·독립성 포함), 보고서에 반영할 점 |
| | `tp_comparability_review` | 비교대상 후보 기능 유사성 AI 권고 — 판례 신호(품목·거래단계·마케팅·연구개발·특수관계 비중·규모·재고)별 판정·근거 원문 문장·확신도·판례, 근거 문장이 원문에 없으면 불명으로 낮춤, 포함·사람 확인·제외 후보 권고(Solar 또는 사용자 AI) |
| | `oecd_tp_guidelines` | OECD 이전가격지침 2022 문단 조회·검색·국조법령 대응표(본문 1,391개 문단, 영문 원문) |
| 대조·판정 (6) | `verify_citations` | 초안 속 문서번호·조문이 실제로 있는지 — 인용마다 결과, 확인하지 못한 까닭은 결과의 상태·사유 칸에 |
| | `verify_statement` | 한 문장을 원문과 글자 대조 |
| | `judge_options` | 진술 여러 개를 조문 1–5개와 한 번에 대조 — `check_options=True`로 진술별 원문·정오 대조, 평가용 인자 `selected_answer`로 최종 답 검증, `mode="evidence"`로 원문만 모아 보기, 근거가 서로 엇갈리면 `상반 근거`와 ‘판단 불가’ |
| | `compare_outcomes` | 같은 쟁점의 납세자 승·패 결정 나란히 |
| | `compare_with_case` | 우리 사실관계와 해석·판례 비교(지지·반대·구별) |
| | `correction_claim_deadline` | 국세의 통상·후발적 경정청구 사유와 청구기한 판정 |
| 세무 메모 (2) | `tax_memo_guide` | 세무 메모·의견서의 따지는 순서(요약 3개 → 쟁점 → 결론 → 사실관계와 전제 → 검토: 구분·과세 여부·세율·조약·절차·관련 세목 → 계산 → 위험 → 다음 단계 → 각주), 구조 스키마, 모양을 보이는 예시(국·영문, 지어낸 사례) |
| | `build_tax_memo` | 구조를 그 순서에 대어 점검하고 실제 각주가 달린 Word(.docx)로 저장(국문은 `audience='both'`로 세무사용과 대표용 한 장을 함께) — 점검: 요약 3개, 쟁점별 근거 규정·적용·결론·인용, 금액과 계산 표 대조, 합계 검산, 각주 일치, 선택 블록(결론 아래 숫자 표·기존 처리 검토·조치 목록·한계), 엑셀을 함께 내면(`head.workings`) 계산 도구 대조 결과(`workings_check`) 기재 여부, 목표 쪽수(`target_pages`, 기본 5쪽). 공제 조건이 미확인이거나 계산 미지원으로 표시한 금액과 그 합계는 확정을 보류. 오류면 파일 없음, 경고는 고쳐 다시 만듦. 저장 위치는 `KOREAN_TAX_MCP_WORK_DIR`(기본 `~/korean-tax-mcp`) 안 |
| 조약·거주자·국내사업장 (22) | `tax_treaty` | 조세조약 96개국 조문(국·영문) |
| | `treaty_withholding_rates` | 배당·이자·사용료 제한세율 |
| | `residency_check` | 거주자·비거주자 3단계 판정(규칙) |
| | `residency_report` | 판정 검토 보고서(기본 사용자 AI, 선택 Solar) |
| | `permanent_establishment_guide` | 국내사업장(고정사업장) 판정 — 법인세법 제94조·소득세법 제120조 요소별, 2016–2026 연도별 |
| | `corporate_residence_guide` | 내국법인·외국법인 판정 — 본점·주사무소·실질적 관리장소(법인세법 제2조, 2018년까지 제1조), 2016–2026 연도별 |
| | `domestic_source_income_guide` | 국내원천소득 구분 — 법인세법 제93조·소득세법 제119조 호별, 신고납부·원천징수 과세방식 |
| | `substance_attribution_guide` | 실질과세·명의 위장 귀속 판정 틀 — 국세기본법 제14조·국제조세조정에 관한 법률 제3조(2020년까지 제2조의2) — 차명·기지회사·도관회사·우회거래 |
| | `cfc_requirements_guide` | 특정외국법인(CFC) 배당간주 요건 판정 — 국제조세조정에 관한 법률 제27조~제29조, 저세율·소액·고정시설·해외지주회사·업종·수동소득을 사업연도·신고일로 갈라 판정, 계산 MCP `cfc_deemed_dividend` 인자 |
| | `exit_tax_requirements_guide` | 국외전출세 요건 판정 — 소득세법 제118조의9, 출국일 10년 중 주소·거소 5년(구간을 날짜로 셈)·직전 연도 말 대주주를 출국일로 판정, 2027년 출국분 국외주식등 제외, 계산 MCP `emigration_exit_tax` 인자 |
| | `foreign_gift_requirements_guide` | 국외 증여 증여세 요건 판정 — 국제조세조정에 관한 법률 제35조(2020년까지 구 제21조), 거주자가 비거주자에게 국외 재산을 증여하면 증여자 납부·면제 요건을 증여일로 판정, 다른 경우는 상증법 제4조의2로 안내, 계산 MCP `foreign_gift_tax` 인자 |
| | `foreign_asset_transfer_guide` | 국외자산 양도소득 납세의무 판정 — 소득세법 제118조의2~제118조의8(국외주식은 2020년부터 제94조제1항제3호다목·제118조제2항), 양도일 현재 거주자·양도일까지 계속 5년 국내 주소·거소(구간을 날짜로 셈)를 양도일로 판정, 세율·기본공제·예정신고, 계산 MCP `stock_capital_gains_tax` 인자 |
| | `foreign_resident_scope_guide` | 외국인 거주자 과세 범위 판정 — 소득세법 제3조제1항 단서, 과세기간 종료일 10년 중 국내 주소·거소 합계 5년 이하(구간을 날짜로 셈)면 국외 발생 소득은 국내 지급·송금분만 과세, 해외금융계좌 신고 면제(국제조세조정에 관한 법률 제54조)·해외현지법인 등 자료 제출 제외(제58조)를 연도별로, 계산 MCP `overseas_account_reporting` 인자 |
| | `offshore_case_guide` | 역외 사안 네 고리 안내 — 국내법에 닿는가·소득이 닿는가·귀속 바로잡기·드러내기 순서로 부를 도구, 해외 자산 신고·자료 제출 의무와 제재 |
| | `treaty_benefit_guide` | 조세조약 혜택 적용 판정 — 조약 발효·상대국 거주자·실질귀속자(국외투자기구 특례)·우회거래·신청 절차, 미적용분 경정청구 기간 |
| | `global_minimum_tax_scope` | 글로벌최저한세 적용 대상 판정 — 다국적기업그룹·연결매출액 7억5천만유로·제외기업·국내구성기업, 사업연도별 시행 규칙과 신고기한 |
| | `related_party_interest_guide` | 국외지배주주·국외특수관계인 지급이자 손금불산입 요건 판정 — 과소자본·소득 대비 과다이자·혼성금융상품과 적용 순서, 사업연도별 조문 |
| | `tp_adjustment_followup_guide` | 기준일 시행본으로 이전가격 조정 뒤 임시유보·배제, 반환 확인, 미반환 금액 처분 구분, 상호합의·대응조정 요건 확인 |
| | `tp_special_transactions_guide` | 기준일에 시행 중인 법률과 시행령으로 정상원가분담·제3자 개입 거래·상계거래의 요건과 근거 확인 |
| | `foreign_pass_through_entity_guide` | 국외투과단체 과세특례 판정 — 국외 단체·현지 출자자 직접 과세·신청 출자자·신청·효과·포기, 신청·신고일 기준 |
| | `royalty_withholding_guide` | 국외 지급 사용료 원천징수 요건 — 소득 구분·국내원천(법인세법 제93조제8호)·조약 제한세율·지방소득세·절차(제98조의6)·세금부담 약정·이전가격, 지급일별 조문(2016–2026), 개인 수취인(소득세법), 미등록 특허 전원합의체 판결 |
| | `interest_withholding_guide` | 국외 지급 이자 원천징수 요건 — 소득 구분(지급보증수수료 구분)·국내원천(법인세법 제93조제1호)·세율(14·20%)·조약 제한세율·지방소득세·실질귀속자·신청서(지급 전 수령·3년, 2026 세무서 제출)·지급 시점(미지급·원본 전입·면제)·세금부담 약정, 과소자본·과다이자는 계산 MCP로, 지급일별 조문(2016–2026), 개인 수취인(소득세법) |
| 문서·서식 (3) | `search_forms` | 별표·서식 |
| | `search_nts_publications` | 국세청 발간책자 본문 |
| | `search_local_documents` | 내 PC PDF 검색(`KOREAN_TAX_MCP_DOCS`) |

모든 도구는 `lang="en"`으로 영어 결과를 받을 수 있습니다.

</details>

<details>
<summary><b>참고 자료 — 어디서 무엇을 가져오나</b></summary>

| 자료 | 범위 | 가져오는 곳 | 도구 |
|---|---|---|---|
| 법령 원문(법률·시행령·시행규칙) | 기준일 시행본, 개정 이력, 부칙, 별표·서식 | 법제처 Open API(조회할 때마다) | `law_article`·`find_article`·`article_history`·`article_addenda`·`search_forms` |
| 행정규칙(고시·훈령·예규) | 외국환거래규정, 국세청 고시 등 | 법제처 Open API | `law_article` |
| 질의회신·판례·심판례 | 요지 검색과 본문 전문 | 국세법령정보시스템 | `search_tax_rulings`·`search_rulings_by_issue`·`get_tax_ruling`·`rulings_by_article` |
| 조세심판원 재결례 | 국세·지방세 | 법제처 특별행정심판재결례 | `search_tribunal_decisions`·`get_tribunal_decision` |
| 기본통칙·세법집행기준 | 통칙 전문, 집행기준은 항목·쪽·링크 | 국세법령정보시스템 | `basic_rules`·`execution_standards` |
| 조세조약 | 96개국 조문(국·영문), 제한세율 | 국세법령정보시스템 | `tax_treaty`·`treaty_withholding_rates` |
| 국세청 발간책자 | 책자 본문 검색 | 국세법령정보시스템 | `search_nts_publications` |
| 국세청 「2025 세법해석 사례집」 | 96건 | 패키지에 내장 | `casebook_search` |
| OECD 이전가격지침 2022 | 본문 1,391개 문단(영문 원문), 국조법령 대응표 | 패키지에 내장 | `oecd_tp_guidelines` |
| 시기 규칙표 | 납세의무 성립·손익 귀속·수입시기·공급시기·양도·증여 취득시기·지방세 기산일 168건 | 패키지에 내장(시행본 대조) | `timing_rules` |
| 이전가격 안내표 | 산출방법, 비교대상 선정 기준, 개별기업보고서 목차 24항목, 쟁점 10개 결정례 | 패키지에 내장(시행본·서식 원문·결정례 요지 대조) | `transfer_pricing_guide`·`transfer_pricing_far`·`transfer_pricing_report`·`transfer_pricing_cases` |
| 조세범 처벌법 규칙 | 2016.1.1. 이후 행위 — 제3조–제22조, 특정범죄 가중처벌 등에 관한 법률 제8조·제8조의2·제16조 | 패키지에 내장(2015.12.29.·2019.1.1.·2021.1.1. 시행본과 2018.12.31. 부칙 대조) | `tax_crime_guide`·`tax_crime_procedure_guide` |
| 세액공제·감면 요건 규칙 | 연구·인력개발비 2016–2026, 고용 2018–2026, 중소기업 조세지원 | 패키지에 내장(각 연도 시행본·부칙·해석 대조) | `rnd_credit_requirements_guide`·`employment_credit_requirements_guide`·`sme_tax_incentives_guide` |
| 세목·소득별 요건 규칙 | 소득세법·상증법·부가가치세법·부동산실명법 2016–2026 시행본·부칙 | 패키지에 내장 | `interest_income_guide`·`dividend_income_guide`·`wage_income_guide`·`business_income_guide`·`pension_income_guide`·`other_income_guide`·`retirement_income_guide`·`one_house_exemption_guide`·`family_business_succession_guide`·`vat_exempt_zero_rate_guide`·`nominee_trust_guide` |
| 거주자 판정 규칙 | 소득세법 제1조의2, 시행령 제2조·제2조의2·제3조, 조약 tie-break | 패키지에 내장 + 조약은 조회 | `residency_check`·`residency_report` |
| 국내사업장 판정 규칙 | 법인세법 제94조·제94조의2, 소득세법 제120조 2016–2026 | 패키지에 내장 | `permanent_establishment_guide` |
| 내국법인 판정·국내원천소득 구분·실질 귀속 규칙 | 법인세법 제2조(2018년까지 제1조)·제93조, 소득세법 제119조, 국세기본법 제14조, 국제조세조정에 관한 법률 제3조(2020년까지 제2조의2) 2016–2026 | 패키지에 내장 | `corporate_residence_guide`, `domestic_source_income_guide`, `substance_attribution_guide` |
| 내 PC 문서 | 지정한 폴더의 PDF | 로컬(`KOREAN_TAX_MCP_DOCS`) | `search_local_documents` |

내장 자료는 확인한 시행본과 확인일을 결과에 함께 돌려줍니다. 그 뒤 개정됐을 수 있으니 적용 연도 조문(`law_article`의 `as_of`)으로 다시 확인하세요.

</details>

<details>
<summary><b>키·환경변수와 데이터 전송</b></summary>

| 키 | 쓰는 곳 |
|---|---|
| 없음 | 해석·판례·통칙·집행기준·사례집·조약·서식·책자 검색, 승패 비교, 요건 안내, 이전가격, 거주자·국내사업장 판정 |
| `LAW_OC` ([open.law.go.kr](https://open.law.go.kr) 무료) | 조문 조회·찾기·개정 이력·부칙, 조세심판원 재결례, 그 해 기준 묶음, 진술·보기 대조, 인용 검증(조문) |
| `UPSTAGE_API_KEY` (선택) | 사실관계 대조·승패 요약·영문 번역·거주자 판정 보고서를 Solar가 수행. 없으면 사용자 AI가 수행 |
| `KOREAN_TAX_MCP_SOLAR_BASE_URL` (선택) | 망분리 환경에서 기관 내부 Solar 사용. 필요하면 `KOREAN_TAX_MCP_SOLAR_KEY`(내부 키)·`KOREAN_TAX_MCP_MODEL`(모델 이름)도 지정 |
| `KOREAN_TAX_MCP_DOCS` (선택) | `search_local_documents`가 검색할 PDF 폴더 |
| `KOREAN_TAX_MCP_WORK_DIR` (선택) | `build_tax_memo`가 Word 파일을 저장하는 폴더(기본 `~/korean-tax-mcp`, `output_dir`은 이 폴더 안에서만) |
| `KOREAN_TAX_MCP_HTTP_TOKEN`·`KOREAN_TAX_MCP_HTTP_HOSTS` (HTTP 모드) | 내 PC 밖 주소로 열 때 필수 — 접속 토큰과 허용 호스트 목록. 브라우저 접속을 허용하려면 `KOREAN_TAX_MCP_HTTP_ORIGINS` |
| `KOREAN_TAX_MCP_CACHE_TTL` (선택) | 법령·국세청 캐시 수명(초, 기본 86400). 옛 이름 `KTM_CACHE_TTL`만 두면 법령 캐시에만 적용 |
| `KOREAN_TAX_MCP_TODAY` (선택) | 기준일을 생략한 조회가 쓰는 '오늘'을 고정(`YYYYMMDD` 또는 `YYYY-MM-DD`, 비워 두면 한국 표준시 오늘). 같은 기준일로 결과를 재현·대조할 때 |
| `LAWCORE_CALL_LOG` (기본 꺼짐) | 파일 경로를 지정하면 법제처·국세청의 전송 시도와 상한 차단을 한 줄씩 기록 |
| `LAWCORE_CALL_BUDGET` (기본 꺼짐) | 0 이상의 정수를 지정하면 프로세스 전체에서 두 사이트의 전송을 합해 그 횟수까지 허용. 재시도 포함 |
| `KOREAN_TAX_MCP_TOOL_GROUPS`·`KOREAN_TAX_MCP_TOOL_PROFILE` (선택) | 처음 표시할 도구 목록. 묶음이 여럿이면 쉼표로 구분. 실행 인자 `--tool-profile`, 묶음 이름, 프로필 순으로 적용 |

옛 이름(`KTM_…`, `KTCM_TOOL_GROUPS`, `KTCM_TOOL_PROFILE`)도 1.x 동안 계속 받습니다. 두 이름을 함께 설정하면 새 이름을 씁니다.

> **데이터 전송 안내** — 기본 동작은 법제처·국세청 공개 API만 호출하며, AI 판단·요약·번역(사실관계 대조, 승패 요약, 영문 번역, 거주자 판정 보고서)은 사용자 AI가 수행합니다. Upstage로 전송되는 내용은 없습니다. 선택: `UPSTAGE_API_KEY`를 설정하면 Solar가 대조·요약·번역·보고서를 수행하며, 이때 입력 내용이 Upstage API(api.upstage.ai)로 전송되니 **개인정보 등 민감정보는 넣지 마세요**. 망분리 환경에서는 `KOREAN_TAX_MCP_SOLAR_BASE_URL`로 기관 내부 Solar에 연결하면 외부 전송 없이 사용할 수 있습니다.

</details>

<details>
<summary><b>함께 쓰면 좋은 지침 (시스템 프롬프트 5줄)</b></summary>

AI가 도구를 언제 부르고, 도구의 답을 언제 믿을지 정해 주는 다섯 줄입니다. 서버 안내문(instructions)에도 같은 규칙이 들어 있지만, 클라이언트에 따라 안내문을 약하게 반영하거나 읽지 않습니다. 아래를 시스템 프롬프트에 넣으면 더 잘 지킵니다(Claude Desktop 프로젝트 지침, Claude Code의 `CLAUDE.md`, 그 밖의 맞춤 지침).

```text
세금 질문에 답할 때 korean-tax-mcp와 korean-tax-calc-mcp를 이렇게 쓴다.
1. 숫자 하나, 판단 하나마다 쓸 수 있는 도구가 있는지 먼저 찾는다. 이름을 모르면 find_tool(korean-tax-calc-mcp)로 찾고, 귀속·공급시기는 timing_rules를 먼저 본다.
2. 도구가 있으면 손으로 풀기 전에 도구부터 부른다.
3. 도구의 답과 내 계산이 다르면 바로 고르지 않는다. 입력을 다시 확인하고, 차이를 가르는 조문을 law_article로 열어 요건을 사실관계에 하나씩 맞춰 본다.
4. 조문에서 도구가 틀렸다는 근거를 못 찾으면 도구의 답을 따른다. 다른 값을 쓰면 그 이유(입력 오류 또는 조문 번호)를 한 줄 적는다.
5. 답이 두 개 나오면(안분 전후, 전체와 과세분 등) 질문이 묻는 하나만 답한다.
```

</details>

<details>
<summary><b>작성 주체(Solar Pro 4·Claude·Codex)와 검토(Antigravity·Claude)·평가 방법</b></summary>

**작성 주체(정확한 고지)**

- 코드 작성: Upstage Solar Pro 4가 처음 짠 뼈대 위에 Anthropic Claude와 OpenAI Codex가 도구 추가·고침·정리를 씁니다.
- 코드 검토: 만든 AI와 다른 모델이 검토합니다. Google Antigravity가 맡고, Antigravity를 쓸 수 없을 때는 만든 쪽과 다른 Claude 모델이 새 창에서 맡습니다. 예전 판은 CodeSolar(서비스 종료)가 검토했습니다.
- 합치는 조건: 검토 통과와 전체 시험 통과. 동작을 바꾸지 않는 정리는 이전 판과 도구 출력을 견줘 다른 곳이 없어야 합칩니다.
- 정답·근거: 시험 정답과 결과의 근거는 법제처 법령 원문(시행본·부칙)과 국세청 해석·조세심판원 재결례 원문에서 가져옵니다.
- 버전별 변경 내용은 [CHANGELOG](https://github.com/UpstageAI/korean-tax-mcp/blob/main/CHANGELOG.md)에 있습니다.

**평가 방법:** Solar Pro 4가 이 MCP 서버들을 도구로 써서 세법 질문에 답하는 종합 평가는 `eval/` 폴더를 참고합니다. 도구 하나하나의 정확도는 `bench/`에서 측정합니다.

</details>

<details>
<summary><b>유의 사항</b></summary>

- 해석·판례는 회신·선고 당시 법 기준입니다. 적용 연도 조문(`law_article`의 `as_of`)과 대조하세요.
- 국세법령정보시스템 공개 조회를 1일 캐시, 0.5초 간격으로 사용합니다. 집행기준은 항목·쪽·링크까지만 제공합니다.
- 법제처·국세청 공개 서비스가 느리거나 점검 중이면 해당 도구가 오류를 돌려줍니다.
- 불복·세무조사 절차 안내는 도구에 정해 둔 시점까지의 시행본과 부칙으로 대조한 것입니다. 그 뒤 기준일은 법제처 연혁에 새 시행본이 없을 때만 같은 규칙으로 답하고 결과에 `연혁 재확인`을 붙입니다(`LAW_OC` 필요). 오늘보다 뒤의 기준일은 오늘 공포돼 있는 개정까지만 반영하며 `앞날 기준일` 한 줄로 알립니다(다음 해는 그 해 시행 개정의 원문 대조를 마친 경우만). 마감일이나 판정이 나오지 않으면 결과의 상태·사유 칸을 보고, 해당 날짜의 조문(`law_article`의 `as_of`)과 부칙을 직접 확인하세요.
- 시기 규칙표(`timing_rules`)는 표를 정리할 때 대조한 시행본 기준이며, 그 시행본은 결과의 `확인 시행본`에 적힙니다. 최근 개정이 걸리는 사안은 `law_article`로 조문을 확인하세요.

</details>

<details>
<summary><b>면책 및 AI 고지 전문</b></summary>

### 면책 및 AI 고지

**면책** — 이 도구의 결과는 **세무 자문이 아닙니다**. 세법 근거를 찾아 보여 주는 참고 자료이며, 실제 신고·세무조사·불복 판단은 세무사·회계사·변호사 등 전문가에게 확인하세요. 해석·판례·조문은 원문 링크로 확인하세요.

이 도구는 **세무사법 제2조의 세무대리**(세무조정계산서 작성, 신고·불복 대리, 세무상담 등)를 수행하지 않으며, 그 업무는 세무사와 등록한 공인회계사·변호사만 할 수 있습니다(세무사법 제20조). 공개된 법령·해석·결정례 원문을 찾아 보여 주는 소프트웨어이고, 데모 화면의 "대표이사 사택 제공 검토" 같은 사례도 자료 조회·정리 기능의 시연일 뿐 사실관계 판단이나 대응 전략 제시가 아닙니다. 사실관계 판단과 대응은 세무 전문가(세무사·회계사·변호사)와 함께 확인해 주세요.

**AI 사용 고지**

- **조회·검색·규칙 판정**(`search_tax_rulings`, `get_tax_ruling`, `law_article`, `residency_check`, 요건 안내, `permanent_establishment_guide` 등)은 코드로 동작합니다 — 생성형 AI가 개입하지 않습니다.
- **생성형 AI가 작성하는 결과**: 사실관계 대조(`compare_with_case`), 승패 요약(`compare_outcomes` `explain=True`), 영문 번역(`lang="en"`), 거주자 판정 보고서(`residency_report`)는 생성형 AI(기본: 사용자 AI, 선택: Upstage Solar Pro 4)가 작성합니다.
- Solar가 작성한 결과(`mode: "solar_cloud"` 또는 `"solar_onprem"`)에는 결과에 `AI 생성 표시` 필드가 함께 반환됩니다. 이 표시의 문구는 AI 기본법 제31조에 따른 것입니다.
- 사용자 AI(`mode: "host_ai"`)가 판단하는 경우는 결과에 AI 생성 표시가 붙지 않으며, 대신 안내 문구에 "판단 결과를 사용자에게 보여 줄 때 AI 생성임을 표시하세요"가 포함됩니다. 실제 표시는 사용자 측 AI 도구에서 수행하세요.

</details>

---

출처: 국세청 국세법령정보시스템 · 법제처 국가법령정보 공동활용 · 국세청 「2025 세법해석 사례집」 · OECD 「Transfer Pricing Guidelines for Multinational Enterprises and Tax Administrations 2022」

MIT © 2026 Upstage · Created by Mia(윤승미)

만든 사람·문의: 윤승미(업스테이지) · seungmi.yoon@upstage.ai — 버그·기능 요청은 GitHub 이슈, 업무 협의는 메일
