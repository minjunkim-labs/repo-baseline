# 다른 모델 패밀리 리뷰 작업

소유자 Mac(macOS, launchd)에 한 번 설치하면 사람 손 없이 도는 교차 리뷰 작업이다. POLICY §3의 권장 리뷰인 「다른 모델 패밀리 리뷰」를 한다. 소비 레포로 복사하지 않는다. 표준 라이브러리만 쓴다.

## 하는 일

- 10분마다 소유자 계정·조직의 열린 PR을 GitHub 검색 한 번으로 본다. 바뀐 PR이 없으면 그 한 번으로 끝난다. 결과가 여러 쪽이면 모든 쪽을 받은 뒤에만 검색 시각을 앞당긴다.
- head가 10분 동안 그대로인 PR만 본다. base에 `.baseline/baseline.py`가 있는 저장소만 보되, 그 파일은 있는지만 확인하고 돌리지 않는다. `review-preflight`는 `install` 때 이 저장소 checkout(도구와 같은 commit)에서 복사해 둔 신뢰본 `baseline.py`로 PR URL을 넘겨 돌린다. 등급이 어려움인 PR만 리뷰한다. 쉬움 PR은 설정 `review_easy` 하나로 켜며 기본은 꺼짐이다.
- **PR head 하나에 리뷰 하나, 도구 하나.** 구현자(그 head까지 커밋한 에이전트)의 모델 패밀리를 모두 빼고, 우선순위(기본 Codex → agy → Grok → Claude Code → Cursor agent, `priority`로 바꾼다)의 첫 도구를 쓴다. 그 도구를 쓸 수 없거나 실패할 때만 다음 도구를 쓰고, 우선순위 끝까지 간다. 낸 지적이 모두 형식·범위 밖이면 그 도구의 실패로 본다. 올리는 리뷰는 하나다.
- 구현자 패밀리는 추정하지 않는다. 모델 이름 없는 Cursor 커밋이 있거나, 자기 메시지에 에이전트 신호가 없고 `ignored_bots`에 없는 봇 커밋이 하나라도 있으면(다른 커밋에 신호가 있어도) `status=skipped`, 「구현자 패밀리를 알 수 없다」를 올린다.
- 지적은 인라인 `COMMENT` 리뷰로만 올린다. 판정하지 않고, PR 본문 Review 칸을 쓰지 않고, 승인·변경 요청을 하지 않는다. 판정은 조율 세션이 `review-report --thread <id>=<판정>`으로 한다. 조율 세션은 이 리뷰를 기다리지 않는다.
- 다른 패밀리의 도구를 하나도 쓸 수 없으면(모두 로그아웃, 남은 도구가 구현자와 같은 패밀리, 최상위 모델·effort 규칙에 걸림 등) 같은 패밀리로 대신 돌리지 않는다. 필수 어려움 리뷰(새 세션)가 따로 있기 때문이다. `status=skipped`와 까닭을 담은 리뷰를 올리고 끝낸다. 조율 세션은 보고에 「다른 회사 모델 리뷰 없음: <까닭>」을 적는다.

## 모델과 effort

- 모델 층은 `review-preflight`가 내는 리뷰 층(어려움이면 무거움)이되 바닥은 무거움·보통이다(POLICY §3). `review_easy`로 쉬움 PR을 볼 때도 무거움·보통 이상으로 돈다. `effort_base`·`effort_raised`를 낮게 적어도 바닥 아래로 내리지 않는다. 실제 모델은 실행할 때마다 사용자 전역 층 표(`tier_table`, 기본 `~/.agents/skills-docs/model-tiers.md`)에서 읽는다. 이 저장소에는 모델 ID를 두지 않는다.
- effort는 리뷰 대상마다 정한다. 기본은 층 표 effort의 보통(`effort_base`)이다. preflight 이유나 바뀐 경로가 `risk_categories`(인증·권한, 돈, 되돌리기 어려운 migration, workflow·CI 권한, 에이전트 설정 폴더, 비밀값)에 걸리거나 바뀐 줄이 `large_diff_lines`(기본 1000) 이상이면 높음(`effort_raised`)으로 올린다(POLICY §3).
- 패밀리의 최상위 모델(설정 `series`의 `rank` 첫 항목)은 쓰지 않는다. 계열 순위를 모르는 모델도 쓰지 않는다. 그래서 Grok은 지금 유일한 모델이 최상위라 빠진다.
- 모델의 최상위 effort 단계도 쓰지 않는다. CLI가 단계를 내면 읽는다(`codex debug models`의 `supported_reasoning_levels`, `cursor-agent models`·`agy models`의 접미). 원하는 단계를 받지 않으면 한 단계 위로 가되 최상위는 건너뛴다. 높음으로 올려야 하는데 그 도구의 높음 칸이 없거나 높음이 최상위 단계면 보통으로 내리지 않고 그 도구를 건너뛰어 다음 도구로 간다.
- 실행 뒤 CLI 출력 봉투의 알려진 메타데이터 필드(`model_metadata`: Claude Code `modelUsage`, Cursor·Grok 최상위 `model`)에서만 실제 모델을 읽어 요청과 비교한다. 모델이 쓴 구조화 출력·응답 안의 값은 읽지 않는다. 거부되거나 바뀌었으면 출력을 버리고 다음 도구로 간다. Cursor는 실제 모델을 읽지 못해도 실패로 친다(`must_report_model`).
- Codex와 agy의 JSON 출력에는 모델 필드가 없다(2026-12-01 Mac 측정). 모델의 자기 보고(「GPT-6」 등)는 믿을 수 없어 쓰지 않는다. 그래서 이 두 도구는 실제 모델을 검증하지 못한 채 요청한 모델로 돌고, 댓글 꼬리에 「모델 검증 불가: CLI가 모델을 내지 않는다」를 적는다. 빈 목록은 `must_report_model`에 없는 도구에서는 실패가 아니다.
- 댓글 꼬리와 표식에 도구, 실제 모델, 층, effort, effort를 정한 까닭(`base`, `risk:<범주>`, `lines:<수>`)을 적는다.

## 설치

사람이 한 번 한다. 각 CLI는 OAuth 구독으로 먼저 로그인해 둔다(API 키는 쓰지 않는다).

```sh
mkdir -p ~/.config/repo-baseline
cp tools/cross-review/config.example.json ~/.config/repo-baseline/cross-review.json   # owners를 고친다
python3 -I tools/cross-review/cross_review.py dry-run    # 대상과 고를 도구만 본다. CLI를 부르지 않고 쓰지 않는다
python3 -I tools/cross-review/cross_review.py install
python3 -I tools/cross-review/cross_review.py status
```

`install`은 `python3` 3.9 이상, `gh auth status`, 층 표, 저장소 루트의 `baseline.py`를 확인하고 도구마다 로그인 상태를 출력한다. 그다음 세 파일과 저장소 루트의 `baseline.py`를 `~/Library/Application Support/repo-baseline/cross-review/`(0700)로 복사하고, 복사본의 sha256을 넣은 launchd 작업 둘을 등록한다.

| 작업 | 언제 | 하는 일 |
| --- | --- | --- |
| `dev.repo-baseline.cross-review` | 10분마다(`interval_sec`), 로드할 때 한 번 | `run`. 자기 파일, `prompt.md`, `baseline.py`의 sha256이 설치 때와 다르면 아무것도 하지 않는다 |
| `dev.repo-baseline.tier-refresh` | 매주 월 10:17 | 층 표 갱신(아래) |

두 작업은 `install`이 검증한 설정 파일을 절대 경로 `--config`로 받는다. 작업 하나라도 등록에 실패하면 `install`은 0이 아닌 코드로 끝나고, `status`는 「설치됨(등록됨)」과 「plist만 있음(등록 안 됨)」을 나눠 보인다. 저장소를 고친 뒤에는 `install`을 다시 돌려야 새 판이 돈다. 제거는 `uninstall`이고, `--purge`를 주면 상태와 로그도 지운다.

파일: 상태 `~/Library/Application Support/repo-baseline/cross-review/state.json`, 잠금은 같은 폴더의 `lock`(`flock`, 겹친 `run`은 바로 끝난다), 로그 `~/Library/Logs/repo-baseline/cross-review.log`(1 MB × 3 회전)와 `tier-refresh.log`.

## 격리 확인

PR 내용은 신뢰하지 않는 입력이다. 도구가 사용자의 MCP 서버(브라우저 제어, 집 자동화 등)·훅·플러그인을 읽으면 프롬프트 주입이 그것들을 부릴 수 있다. 그래서 도구마다 「실행마다 사용자 설정을 안 읽는다」를 확인해야 `isolated_tools`에 넣는다.

- Codex(확인함, 2026-12-01 Mac): `codex exec`는 `~/.codex/config.toml`의 MCP 서버를 모두 불러온다. `-c 'mcp_servers={}'`로는 막지 못한다. `--ignore-user-config`(`$CODEX_HOME/config.toml`을 읽지 않고 인증은 그대로 `CODEX_HOME`을 쓴다)는 막는다. 로그인은 유지되고 MCP는 0개다. argv에 `--ignore-user-config`가 들어 있다.
- agy(미확인, 꺼짐): 사용자 MCP 서버를 모두 불러오고(`agy mcp list`에 여러 개 켜짐) 실행마다 끄는 플래그를 아직 확인하지 못했다. 기본으로 꺼져 있다. 프롬프트를 `-p`의 인자로 주므로 같은 사용자의 프로세스 목록(`ps`)에 보이고 인자 길이 한도(ARG_MAX)에 걸린다. 그래서 프롬프트가 `max_agy_prompt_bytes`(기본 256 KB)를 넘으면 agy를 까닭과 함께 건너뛴다.
- Claude Code, Cursor, Grok(미확인, 꺼짐): `-p`가 사용자 훅·플러그인·MCP를 읽을 수 있다. Mac에서 검증하지 않았다.

agy·claude·cursor·grok을 `isolated_tools`에 넣기 전에 Mac에서 도구마다 확인한다.

1. 사용자 설정에 확인용 MCP 서버(호출되면 파일을 남기는 것)와 훅 하나를 둔다.
2. 이 작업의 argv로 도구를 돌리고, 시작 이벤트나 로그에 그 서버가 뜨는지, 훅이 도는지 본다. `agy mcp list`·`claude mcp list` 같은 목록 명령은 실행 때의 상태가 아니므로 근거가 못 된다.
3. 하나도 안 뜨고 로그인은 유지되는 플래그나 설정 조합을 argv에 넣는다(예: 설정 폴더를 빈 곳으로 돌리는 환경변수나 도구의 설정 무시 플래그).
4. PR 내용에 주입 문구를 넣은 가짜 프롬프트로 한 번 더 확인하고, 확인일과 함께 이 README에 적은 뒤 `isolated_tools`에 더한다.

## 층 표 주간 갱신

`tier_refresh.py`는 층 표 하나만 고친다. 고치는 경우는 하나뿐이다: 고정 ID 칸을 같은 패밀리·같은 계열·같은 접미의 더 새 버전으로 바꾸는 것. 후보는 그 CLI의 모델 목록과 층 표 「출처」의 공식 문서에 모두 있어야 한다(문서는 낱말 단위로 맞춘다). 새 후보로 그 행의 effort 열을 고를 수 없게 되면 바꾸지 않고 알린다. 쓰기 직전에 층 표를 다시 읽어 그 사이 바뀌었으면 쓰지 않는다. 바꿀 때는 `model-tiers.md.<시각>.bak`을 남기고(10개), 그 칸과 「출처」 확인일만 바꾸고, macOS 알림을 띄운다. Claude Code 행이 바뀌면 클라우드 사본(계정 스킬)은 손으로 맞춘다.

알리기만 하고 고치지 않는 것: 계열이 바뀌는 후보(최상위로 가는 것 포함), 순위 목록에 없는 새 계열(이름, 본 곳(CLI 목록이나 문서 URL), 층 표의 지금 값을 알린다. 소유자가 정한 뒤 층 표를 고친다), 목록에서 사라진 모델, 문서에 없는 후보, 모호한 후보, 최상위 단계인 effort 칸, 층 표에 이미 있는 최상위 계열 칸(이때는 아무것도 고치지 않는다). effort 칸은 고치지 않는다. headless 에이전트는 쓰지 않는다.

## 보안 경계

- PR 제목·본문·diff·파일·커밋 메시지는 신뢰하지 않는다. CLI는 매번 새로 만든 빈 임시 폴더(0700)에서 돈다. PR checkout을 만들지 않으므로 PR 트리의 `AGENTS.md`, 훅, `.mcp.json`, 각 도구의 설정 폴더가 적용되지 않는다. 필요한 내용은 REST로 받아 프롬프트 하나에 넣고, 랜덤 경계 문자열로 감싼다.
- 격리가 확인된 도구만 쓴다(설정 `isolated_tools`, 기본 `["codex"]`). 목록에 없는 도구는 로그인돼 있어도 「격리 미확인(사용자 MCP·훅)」으로 건너뛴다. 사용자 MCP 서버·훅·플러그인이 프롬프트 주입 경로가 되기 때문이다. 확인된 것과 추가 절차는 「격리 확인」에 있다.
- 읽기 전용 모드와 sandbox를 쓰고 자동 승인 플래그(`--dangerously-skip-permissions`, `--yolo`, `--force`, `--always-approve`)는 쓰지 않는다. 실행 뒤 임시 폴더가 바뀌었으면 출력을 버린다.
- 자식 프로세스 환경은 `PATH HOME USER LANG TMPDIR`만 넘긴다. `gh`와 preflight에는 gh 설정 위치(`GH_CONFIG_DIR`, `XDG_CONFIG_HOME`, 있을 때만)를 더한다. `GH_TOKEN` 등 다른 변수는 넘기지 않는다. CLI는 자기 OAuth 저장소로 인증한다.
- GitHub에서 받은 코드는 돌리지 않는다. preflight는 설치 때 복사하고 해시를 고정한 신뢰본 `baseline.py`만 쓴다.
- 올리기 전에 출력을 검사한다. 리뷰 본문과 댓글마다 흔한 토큰·키 형식과 `gh auth token`의 값(실행마다 한 번 읽고 로그에 쓰지 않는다)을 찾는다. 걸리면 아무것도 올리지 않고 상태에 `status=failed`, 「출력 검사 실패」로 남기며, 로그에는 걸렸다는 사실만 적는다.
- 모델 출력은 검증한다: 바뀐 파일의 head 줄 안인 지적만, P0 → P1 → P2 순으로 10개(P2 5개)까지. `@` 멘션, 줄 머리 `/`, `<!--`, 링크·이미지를 무력화한다.
- GitHub에 쓰는 것은 `POST pulls/{n}/reviews`와 (파일 단위 댓글이 리뷰에 안 들어가면) `POST pulls/{n}/comments`뿐이다. 대체 경로에서는 파일 댓글을 먼저 하나씩 올리고 `done` 표식이 든 리뷰를 맨 끝에 올린다. 중간에 실패하면 상태에 남은 것만 다음 실행에서 이어 올리고(도구를 다시 부르지 않는다), `max_failed_runs`번 넘게 실패하면 `done` 없이 멈춘다. 게시 직전에 head를 다시 보고 바뀌었으면 올리지 않는다. 표식은 gh 로그인 계정이 쓴 리뷰에서만 읽는다.
- fork PR, draft PR, `.env*`를 건드린 PR(preflight 종료 코드 1)은 보지 않는다. diff에서도 `.env*`를 뺀다.

## 표식

리뷰 본문 끝에 head마다 하나:

```
<!-- repo-baseline:cross-review v=1 head=<sha> tool=<도구> family=<패밀리> status=<done|failed|skipped> implementer=<…> tier=<층> effort_col=<열> why=<까닭> -->
```

같은 head에 표식이 있으면 다시 보지 않는다. 한 PR에서 리뷰하는 head는 3개(`max_rounds`)까지이고, 2라운드부터는 직전 리뷰 head부터의 diff만 준다(force push면 전체). 도구가 모두 실패한 head는 다음 실행에서 다시 하고, 세 번째에도 실패하면 `status=failed`를 남긴다.

## 근거 (2026-12-01 확인)

- Codex: [Config reference](https://developers.openai.com/codex/config-reference), Mac의 `codex exec --help`, `codex debug models`
- agy: [Antigravity CLI reference](https://antigravity.google/docs/cli/reference/), Mac의 `agy --help`(`-p`, `--model`, `--effort`, `--output-format`, `--json-schema`, `--sandbox`, `--mode plan`, `--settings`)와 `agy models`
- Grok: [Headless & Scripting](https://docs.x.ai/build/cli/headless-scripting)(지금은 docs.grok.com으로 옮겨진다, 2026-12-01 확인). `-p`, `-m`(`--model`), `--cwd`, `--output-format`, `--no-auto-update`만 있다. `--prompt-file`, `--sandbox`, `--effort`, `--max-turns`, `--disallowed-tools`를 적은 공식 문서는 찾지 못했다(CLI에 딸린 가이드에만 있다). Grok은 지금 쓰지 않는다
- Cursor: [CLI permissions](https://cursor.com/docs/cli/reference/permissions), Mac의 `cursor-agent --help`, `cursor-agent models`
- Claude Code: [CLI reference](https://code.claude.com/docs/en/cli-reference), [Model config](https://code.claude.com/docs/en/model-config)
- GitHub: [Pull request reviews](https://docs.github.com/en/rest/pulls/reviews), [Search issues](https://docs.github.com/en/rest/search/search), [Conditional requests](https://docs.github.com/en/rest/using-the-rest-api/best-practices-for-using-the-rest-api)

## Mac에서 확인할 것

코드는 Linux에서 가짜 runner로 시험했다. 「확인함」은 2026-12-01 소유자 Mac에서 잰 결과다.

확인함:

1. Codex `codex exec ... -s read-only --json`은 ChatGPT OAuth 로그인으로 headless 동작하고, 작업 폴더에 쓰지 않으며, `--output-schema`와 `-o`를 따른다. 단 사용자 MCP 서버를 모두 불러오므로 `--ignore-user-config`를 쓴다(「격리 확인」). JSON 이벤트에 모델 필드가 없고 모델의 자기 보고는 틀린다(「GPT-6」). 그래서 Codex의 실제 모델은 검증할 수 없다.
2. agy는 `-p`가 다음 인자를 프롬프트로 받는다(`agy -p --mode plan`은 「-p took --mode as its prompt」로 실패). 프롬프트를 `-p`의 값으로 준다: `agy -p '<프롬프트>' --mode plan --sandbox --output-format json --json-schema '<스키마>' --model gemini-4-hydrogen-medium`이 종료 코드 0으로 끝났다. 출력 JSON 최상위에 `structured_output`(스키마 객체), `response`, `status`, `usage`가 있고 모델 메타데이터는 없다. 이 작업은 `structured_output`에서 지적을 읽고 없으면 `response`를 파싱한다. agy는 사용자 MCP 서버를 모두 불러오고 실행마다 끄는 플래그가 확인되지 않아 `isolated_tools`에서 빠져 있다.
3. Claude Code `-p`와 Cursor agent가 사용자 훅·플러그인·MCP를 읽는지는 Mac에서 검증하지 못했다. 그래서 `isolated_tools`에서 빠져 있다.
4. Codex·agy의 실제 모델은 검증할 수 없다(모델 검증 불가). 댓글 꼬리에 그렇게 적는다.
5. `-s read-only`만으로는 셸 명령이 돌아 작업 폴더 밖 파일을 읽을 수 있었다. `features.shell_tool=false`와 `web_search="disabled"`를 주면 도구 없이 답했다(2026-12-01 실측).

아직 확인하지 못한 것:

1. launchd(zsh 프로필 없음)에서 각 CLI가 OAuth 키체인을 읽는지.
2. 도구를 끄는 플래그가 실제로 동작하는지(Claude `--tools ""`, Cursor `--mode ask`, Codex `-s read-only`의 웹 검색), 빈 폴더에서 신뢰 확인 없이 headless가 끝나는지(Claude·Cursor).
3. agy에서 `--effort`와 effort 접미 모델 ID를 함께 줄지. 이 작업은 접미 ID를 줄 때 `--effort`를 주지 않는다.
4. Claude·Cursor의 JSON 출력에서 findings와 실제 모델이 어디 있는지, `cursor-agent models`·`agy models`의 출력 형식(줄마다 첫 낱말을 ID로 읽는다), `codex debug models`의 JSON 형식.
5. `gh api -i`가 304에 헤더를 출력하는지, 검색의 `user:` 한정자를 여럿 주면 OR로 묶이는지, 리뷰 생성 API의 `comments[]`가 `subject_type: "file"`을 받는지(안 받으면 `pulls/{n}/comments`로 따로 단다).
6. launchd에서 `osascript` 알림이 뜨는지.
7. 신뢰본 `baseline.py`는 이 저장소의 판이라 대상 저장소의 `.baseline/` 판과 다를 수 있다. 등급이 대상 저장소의 `review-preflight`와 같은지. 등급 규칙이 바뀌면 이 저장소를 갱신하고 `install`을 다시 돌린다.
