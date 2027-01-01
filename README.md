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

기본 설정 그대로 연결하면 됩니다. 필요한 도구는 AI가 `find_tool`로 알아서 찾아 부릅니다.

## 작동 방식

판단과 결론은 사용자의 AI와 전문가 몫입니다. 이 서버는 근거를 가져옵니다.

```mermaid
flowchart LR
  Q["AI의 질문 — 한국어 또는 영어(lang=en)<br/>법령·조문·기준일·사실관계"]
  Q --> N["처음 보이는 도구 5개<br/>나머지는 AI가 find_tool로 찾아 부름"]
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

단계별 설명은 [사용 안내](https://github.com/UpstageAI/korean-tax-mcp/blob/main/docs/guide.md)에 있습니다.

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

**더 보기**

- [도구 전체 표와 참고 자료](https://github.com/UpstageAI/korean-tax-mcp/blob/main/docs/tools.md)
- [사용 안내](https://github.com/UpstageAI/korean-tax-mcp/blob/main/docs/guide.md): 작동 방식 자세히 · 세 서버를 함께 쓰는 흐름 · 외국 기업·주재원·한국 자회사 · 영어로 쓰기 · 개발자용 · 시스템 프롬프트 5줄 · 작성 주체·검토·평가 방법 · 유의 사항

**링크** — [English README](https://github.com/UpstageAI/korean-tax-mcp/blob/main/README-EN.md) · [사이트](https://upstageai.github.io/korean-tax-mcp/) · [영문 사례(외국 기업·주재원)](https://upstageai.github.io/korean-tax-mcp/use-cases/) · [llms.txt](https://github.com/UpstageAI/korean-tax-mcp/blob/main/llms.txt) · [CHANGELOG](https://github.com/UpstageAI/korean-tax-mcp/blob/main/CHANGELOG.md) · 짝 서버 [korean-tax-calc-mcp](https://github.com/UpstageAI/korean-tax-calc-mcp)(계산) · [korean-report-hwpx](https://github.com/UpstageAI/korean-report-hwpx)(공문서 HWPX)

---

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

## 고급·개발자 설정

대부분은 볼 필요가 없습니다. 처음 보이는 도구 목록을 미리 고정하고 싶을 때, HTTP로 서버를 띄울 때만 보세요.

### 실행 방식

- 기본 연결 방식은 stdio입니다. HTTP로 띄우려면 `korean-tax-mcp --http`를 실행합니다(기본 `127.0.0.1:8000`, 경로 `/mcp`, `--host`·`--port`로 변경).
- 내 PC 밖 주소로 열 때는 `KOREAN_TAX_MCP_HTTP_TOKEN`과 `KOREAN_TAX_MCP_HTTP_HOSTS`를 반드시 설정합니다. HTTP 모드에서는 Word 파일 저장(`build_tax_memo`)을 쓸 수 없습니다.

### 도구 묶음: 필요한 묶음만 켜세요

- 처음 연결하면 조문(`find_article`·`law_article`)과 해석·판례(`search_tax_rulings`·`get_tax_ruling`) 도구, 그리고 도구 찾기(`find_tool`)만 보입니다. 다른 분야는 `find_tool(query="부칙")`으로 찾습니다. stdio와 HTTP 옛 규약에서는 `find_tool(group="history")`로 연 뒤 도구 목록을 새로 고치면 추가됩니다. HTTP 새 규약(2026-07-28)에서는 대화 중에 열 수 없으니 [시작 설정](#도구-묶음-필요한-묶음만-켜세요)으로 정하세요. 조문은 `as_of`에 기준일(YYYYMMDD)을 넣어 조회하세요.
- 처음부터 전체 목록이 필요하면 실행 인자에 `--tool-profile full`을 넣거나 `env`에 `"KOREAN_TAX_MCP_TOOL_PROFILE": "full"`을 넣고 다시 연결하세요.
- 묶음 이름은 `find_tool()` 결과에, 묶음을 연 뒤 보이는 도구는 `find_tool(group=...)` 결과에 나옵니다. 묶음을 열 수 없으면 그 이유가 오류 문구에 나옵니다.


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

['도구 전체' 표](https://github.com/UpstageAI/korean-tax-mcp/blob/main/docs/tools.md)의 묶음은 설명을 위한 분류라 여기의 묶음 이름과 다릅니다.

---

출처: 국세청 국세법령정보시스템 · 법제처 국가법령정보 공동활용 · 국세청 「2025 세법해석 사례집」 · OECD 「Transfer Pricing Guidelines for Multinational Enterprises and Tax Administrations 2022」

MIT © 2026 Upstage · Created by Mia(윤승미)

만든 사람·문의: 윤승미(업스테이지) · seungmi.yoon@upstage.ai — 버그·기능 요청은 GitHub 이슈, 업무 협의는 메일
