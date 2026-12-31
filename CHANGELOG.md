# Changelog

1.10.0까지의 변경 기록은 [docs/changelog/1.10.0-and-earlier.md](https://github.com/UpstageAI/korean-tax-mcp/blob/main/docs/changelog/1.10.0-and-earlier.md)에 있습니다.

## 1.10.2 (2026-12-31)

README를 설치·처음 다섯 개·묶음 켜기 중심으로 줄이고 도구 표와 안내를 docs로 옮김

- README를 설치, 처음 보이는 도구 다섯 개, 도구 묶음 켜기 중심으로 줄였습니다. 도구 전체 표와 참고 자료는 `docs/tools.md`(영문 `docs/tools-en.md`)로, 작동 방식·외국 기업 안내·영어로 쓰기·시스템 프롬프트·작성 주체·유의 사항은 `docs/guide.md`(영문 `docs/guide-en.md`)로 옮겼습니다.
- 1.10.0까지의 변경 기록은 내용 그대로 `docs/changelog/1.10.0-and-earlier.md`로 옮겼습니다.

## 1.10.1 (2026-12-31)

설정 시험의 규약 상수를 짧은 이름으로 가져옴

- 옛 환경변수 이름 `KTCM_TOOL_GROUPS`·`KTCM_TOOL_PROFILE`에서 값을 읽으면 새 이름 `KOREAN_TAX_MCP_TOOL_GROUPS`·`KOREAN_TAX_MCP_TOOL_PROFILE`을 stderr에 알립니다. 옛 이름은 계산 서버(korean-tax-calc-mcp)도 읽고 두 서버의 묶음 이름이 달라서, 계산용 값 때문에 세법 서버가 시작하지 못할 때 까닭을 알기 어려웠습니다. 옛 이름은 1.x 동안 계속 받고, 읽는 차례와 종료값은 그대로입니다.
- HTTP 새 규약(2026-07-28)으로 붙으면 서버 안내 글이 대화 중에 묶음을 켤 수 없고 서버를 띄울 때 정한다고 알립니다. 전에는 켤 수 없는 `find_tool(group=…)`을 권했습니다. stdio와 HTTP 옛 규약의 안내 글은 그대로입니다.
