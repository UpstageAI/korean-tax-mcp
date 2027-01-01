# Changelog

1.10.0까지의 변경 기록은 [docs/changelog/1.10.0-and-earlier.md](https://github.com/UpstageAI/korean-tax-mcp/blob/main/docs/changelog/1.10.0-and-earlier.md)에 있습니다.

## 1.10.4 (2027-01-01)

해석·판례 찾기가 등록일 시작·끝을 지키게 고침: 국세청에 등록일 기준으로 조회하고 받은 줄도 다시 거름, 틀린 날짜는 입력 오류

- `search_tax_rulings`가 등록일 시작(`since`)·끝(`until`)을 지킵니다. 그동안 국세청 조회가 두 날짜를 쓰지 않아 기간 밖 문서가 섞였습니다. 이제 국세청에 등록일 기준으로 조회하고, 받은 문서도 양 끝 날짜를 포함해 한 번 더 거릅니다. 이때 뺀 문서가 있으면 `부분 결과`에 적습니다.
- 지방세 질문에 붙는 `조세심판원 결정례`는 기간을 넣으면 의결일로 거르고 그 사실을 `주의`에 적습니다.
- 없는 날짜, 여덟 자리가 아닌 날짜, 시작이 끝보다 늦은 기간은 입력 오류로 알립니다.
- `search_rulings_by_issue`의 `선정: 최근`에도 `recent_years`보다 먼저 등록된 문서가 섞이지 않고, 뺀 문서가 있으면 `부분 결과`에 적습니다.

## 1.10.3 (2027-01-01)

CHANGELOG.md를 다시 두고 변경 기록 링크와 문서의 틀린 곳 셋을 고침

- 저장소 맨 위에 `CHANGELOG.md`를 다시 두고 1.10.1부터의 변경 기록을 담았습니다. 1.10.0까지의 기록은 `docs/changelog/1.10.0-and-earlier.md`에 있습니다. README와 안내 문서, PyPI의 변경 기록 링크도 새 `CHANGELOG.md`를 가리킵니다.
- 문서의 틀린 곳 셋을 고쳤습니다. 안내와 도구 표의 `timing_rules` 규칙 수를 실제 수인 169로 맞췄고(영문 안내는 90, 나머지는 168로 적혀 있었습니다), `llms.txt`에는 상태 없는 HTTP로 붙어도 처음에 짧은 목록이 보인다고 적었으며, `CONTRIBUTING.md`의 면책 링크는 실제 제목으로 갑니다.

## 1.10.2 (2026-12-31)

README를 설치·처음 다섯 개·묶음 켜기 중심으로 줄이고 도구 표와 안내를 docs로 옮김

- README를 설치, 처음 보이는 도구 다섯 개, 도구 묶음 켜기 중심으로 줄였습니다. 도구 전체 표와 참고 자료는 `docs/tools.md`(영문 `docs/tools-en.md`)로, 작동 방식·외국 기업 안내·영어로 쓰기·시스템 프롬프트·작성 주체·유의 사항은 `docs/guide.md`(영문 `docs/guide-en.md`)로 옮겼습니다.
- 1.10.0까지의 변경 기록은 내용 그대로 `docs/changelog/1.10.0-and-earlier.md`로 옮겼습니다.

## 1.10.1 (2026-12-31)

설정 시험의 규약 상수를 짧은 이름으로 가져옴

- 옛 환경변수 이름 `KTCM_TOOL_GROUPS`·`KTCM_TOOL_PROFILE`에서 값을 읽으면 새 이름 `KOREAN_TAX_MCP_TOOL_GROUPS`·`KOREAN_TAX_MCP_TOOL_PROFILE`을 stderr에 알립니다. 옛 이름은 계산 서버(korean-tax-calc-mcp)도 읽고 두 서버의 묶음 이름이 달라서, 계산용 값 때문에 세법 서버가 시작하지 못할 때 까닭을 알기 어려웠습니다. 옛 이름은 1.x 동안 계속 받고, 읽는 차례와 종료값은 그대로입니다.
- HTTP 새 규약(2026-07-28)으로 붙으면 서버 안내 글이 대화 중에 묶음을 켤 수 없고 서버를 띄울 때 정한다고 알립니다. 전에는 켤 수 없는 `find_tool(group=…)`을 권했습니다. stdio와 HTTP 옛 규약의 안내 글은 그대로입니다.
