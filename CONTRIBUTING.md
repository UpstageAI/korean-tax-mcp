# Contributing to korean-tax-mcp

Thank you for helping improve these tax-law lookup tools. 기여해 주셔서 감사합니다. 이슈와 PR은 한국어·영어 모두 환영합니다.

By participating you agree to the [Code of Conduct](CODE_OF_CONDUCT.md). Report security problems privately as described in [SECURITY.md](SECURITY.md).

## Reporting a wrong number or statute (계산·조문 오류 제보)

Open an issue with the "Wrong result or statute" form and include:

- **Tool name** (e.g. the MCP tool you called)
- **Inputs** you passed (remove any personal or company data)
- **Actual result** and **expected value**, with the basis: law name, article, and the effective date you applied (시행일, and the 부칙 application rule if the amendment matters)
- **Version** (`pip show korean-tax-mcp`) and the client you used

A report with the statute and the effective date can usually be fixed and covered by a test right away.

## Running tests (테스트 실행)

세무조사·불복 도구의 확인일을 갱신할 때는 시행본과 부칙을 먼저 대조합니다. [대조한 원문과 갱신 절차](docs/procedure-verification.md)

The same commands CI runs (`.github/workflows/test.yml`, Python 3.10–3.12):

```bash
python -m pip install --upgrade pip
python -m pip install -e . pytest
python -m pip install ruff && ruff check . --select E9,F821
python -m pytest -q tests
KOREAN_TAX_MCP_BLOCK_NET=1 python -m pytest -q tests   # same suite with the network blocked (CI job "test-offline")
```

Run the full suite locally before opening a pull request.

### 녹화 출력 대조와 갱신

`python -m pytest -q tests/test_confirmed_network_samples.py`는 녹화 당시 날짜와 빈 캐시에서 도구 출력을 바이트로 대조합니다. 입력 이름은 `tests/fixtures/recorded/inputs/`에서 찾을 수 있습니다. 예를 들어 다음 명령으로 변경 내용을 먼저 확인하고, 의도한 변경일 때만 두 번째 명령을 실행합니다.

```bash
python -m scripts.replay_recorded_samples law_article-1 --diff
python -m scripts.replay_recorded_samples law_article-1 --update-output
```

두 명령 모두 오프라인으로 실행합니다. 갱신은 선택한 입력의 `output.json`만 교체하며, 교체하기 전에 `--diff`와 같은 차이를 먼저 출력합니다. 녹화에 없는 요청이 생기거나, 녹화 출력에 없던 오류 칸(`error`, `오류 종류`, `error_kind`)이 재생 출력에 생기면 갱신을 중단합니다. 녹화·재생 프로세스에는 고정한 설정만 넘기고 셸에 있던 다른 `KOREAN_TAX_MCP_*` 설정은 지웁니다. 사용하지 않은 응답 수는 입력별 시험 로그에서 확인할 수 있습니다. 이 수가 `tests/test_confirmed_network_samples.py`의 기준값보다 2개 넘게 늘면 시험이 실패하므로, 승인을 받아 그 입력을 다시 녹화하고 기준값을 고칩니다.

원본을 가져올 때는 `python -m scripts.pack_recorded_samples pack <recorded_inputs> <새 폴더>`를 실행합니다. 모든 파일을 복원해 원본과 바이트가 일치하는지 확인한 뒤에만 새 폴더를 만듭니다. 압축 묶음을 다시 펼칠 때는 같은 명령에서 `pack`을 `unpack`으로 바꾸고 압축 묶음을 첫 번째 경로로 지정합니다.

법제처·국세청 실조회가 필요한 작업 스크립트는 사람의 승인을 받은 뒤 두 변수를 설정하고 시작합니다.

```bash
export LAWCORE_CALL_LOG=lawcore-calls.jsonl
export LAWCORE_CALL_BUDGET=10
```

두 사이트가 한 프로세스의 상한을 공유하며 재시도도 한 번씩 셉니다. 처음에는 10회로 두고, 더 조회할 계획을 승인받은 뒤에만 올립니다. 로그에는 한국 시각, 조회 대상과 식별 값, 차단 여부와 `attempt`가 한 줄씩 쌓입니다. `attempt`는 프로세스 전체의 연번입니다. 재시도와 상한으로 막힌 시도에도 다음 번호를 붙입니다. 같은 도구 호출에서 이미 받은 응답을 재사용하면 기록과 상한을 쓰지 않습니다. 상한을 0으로 두면 첫 요청부터 막습니다.

다른 호스트에서 이 동작을 쓰려면 도구 진입점에서 `lawcore.memo.request_scope()`를 열고 작업 스레드에 `contextvars.copy_context()`를 전달합니다. 시간 예산이 있는 호스트는 `wait=`에 남은 시간까지만 Future를 기다리는 함수를 넘깁니다.

부칙 조회가 상한에 막히면 `article_addenda`는 사유를 `부칙` 안의 `부분 결과`에 두고, `law_article`은 이를 응답 최상위 `부분 결과`로 올립니다.

## Pull request rules

- **Cite the statute for every rule and number.** Give the law name, article, 공포번호 and 시행일, checked against the statute text. Do not rely on summaries or memory.
- **Apply the amendment's effective-date rule (부칙).** Rates and limits are split by year or effective date according to the 부칙 적용례; do not replace an old value wholesale.
- **Answer tests are hand-computed from the statute**, not copied from the tool's output, and include boundary cases (thresholds, bracket edges, the day before/after an effective date).
- **New or renamed tools must update the tool tables (`docs/tools.md`, `docs/tools-en.md`) and tool counts** (`README.md`, `README-EN.md`, and other files that list tools such as `llms.txt`) so the consistency tests pass in CI.
- **Tool descriptions start with an English line**, followed by Korean detail.
- **No secrets.** Never commit API keys (`LAW_OC` or `UPSTAGE_API_KEY`), tokens, or personal data, including in tests and fixtures.
- Docs-only changes do not need a version bump; maintainers handle releases and `CHANGELOG.md`.

## Keeping the law.go.kr key out of the repo (법제처 OC 키 유출 방지)

The 법제처 Open API puts the key in the request URL (`…?OC=<key>&…`) and echoes that URL back inside response links, so a saved response or a copied source link carries the key with it. Four guards:

- **Masked on receipt.** `korean_tax_mcp.law._get` returns responses with every `OC=<value>` replaced by `OC=***`; the key exists only in the outgoing request URL.
- **Repository scan.** `tests/test_oc_key_guard.py` runs `scripts/check_no_oc_key.sh --all` over every tracked file in CI. Placeholders such as `OC=***`, `OC={oc}`, `OC=test`, `YOUR_KEY` pass.
- **Pre-commit hook.** Install once per clone (covers every worktree): `bash scripts/check_no_oc_key.sh --install`. A commit whose staged files contain a key-shaped value is refused; the hook prints file and line only, never the value.
- **Saving raw responses (원자료 저장).** Pass anything fetched from law.go.kr through the masking helper before it touches disk: `curl -s "$URL" | python scripts/redact_oc.py > raw/law_xxx.json`, or in Python `from korean_tax_mcp import scrub_oc` and `json.dump(scrub_oc(data), f)`. Already-saved files: `python scripts/redact_oc.py raw/*.json`. Do not `echo` a URL that contains the key and do not run such commands under `set -x`; keep the URL in a variable.

If a key was pushed, masking the file is not enough (it stays in history): reissue the key at open.law.go.kr.

## Review

Every pull request runs the test workflow and an automated CodeSolar review. Address its comments or reply with the reason you disagree; a maintainer merges after both pass.

## Disclaimer (면책)

These tools are not tax advice. Results are reference material that shows the statutory basis and the calculation; confirm real filings, audits, and appeals with a qualified professional and check the original statute text. See the [README disclaimer](https://github.com/UpstageAI/korean-tax-mcp#면책-및-ai-고지).
