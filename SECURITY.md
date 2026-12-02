# Security

- 공개 자료를 조회합니다. 로컬 실행에서 build_tax_memo는 작업 폴더에 Word 파일을 쓰고, search_local_documents는 운영자가 지정한 PDF 폴더를 색인합니다. 키는 환경변수로 받습니다.
- 키(`LAW_OC`, `UPSTAGE_API_KEY`)는 로그·캐시에 저장하지 않습니다. 캐시(`~/.cache/korean-tax-mcp`)에는 공개 조회 결과만 저장됩니다.
- 보안 문제는 공개 이슈 대신 GitHub의 "Report a vulnerability"(Security Advisories)로 알려 주세요.
