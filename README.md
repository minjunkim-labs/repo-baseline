# repo-baseline

1인·소규모 팀이 언어·스택·에이전트 도구(어떤 코딩 에이전트든)와 관계없이 바로 안전하게 개발을 시작하게 하는 최소 기준이다.
규칙은 [POLICY.md](POLICY.md)다. 도구는 표준 라이브러리만 쓰는 `baseline.py` 하나다(Python 3.9 이상). 코어(`core/`)를 저장소에 복사하고, 복사한 파일이 그 판과 같은지 `check`가 본다.

## 시작

- 새 저장소: `python3 -I <repo-baseline 클론>/baseline.py init .`
- 이미 있는 저장소(v1 소비 레포 포함): `python3 -I <repo-baseline 클론>/baseline.py migrate .`로 충돌과 계획을 보고, 막힘을 푼 뒤 `--apply`로 쓴다.
- 판 올리기: [릴리스 노트](docs/releases/)에서 판을 올리기 전에 할 일을 먼저 한 뒤 `python3 -I .baseline/baseline.py upgrade v<X.Y.Z>`를 돌린다.

순서와 확인 명령은 [docs/start.md](docs/start.md)에 있다. 에이전트에게 맡기려면 [prompts/setup.md](prompts/setup.md) 하나를 첨부한다.

## 명령

소비 레포에서는 고정한 사본 `.baseline/baseline.py`로 부른다: `python3 -I .baseline/baseline.py <명령>`. `init`·`migrate`는 아직 사본이 없으므로 repo-baseline 클론의 `baseline.py`로 부른다. `upgrade`·`issue-view`·`review-*`·`unlabel`·`enqueue`·`github`은 GitHub을 `gh`로 부르므로 로그인된 `gh`도 있어야 한다. 태그와 PR을 읽는 방식은 [docs/start.md](docs/start.md) 첫 문단에 있다.

| 명령 | 하는 일 |
| --- | --- |
| `init <경로>` | 빈 저장소에 코어를 복사하고 `.gitignore`에 비밀값 줄을 더한다. 코어 파일이 하나라도 있으면 아무것도 쓰지 않고 `migrate`를 가리킨다 |
| `migrate <경로> [--apply]` | 기존 저장소의 충돌(막힘·확인), 쓸 계획, `commands.json` 초안을 출력한다. 막힘이 없을 때만 `--apply`가 쓴다 |
| `upgrade <태그>` | 관리 블록·관리 파일·`.gitattributes` 맨 앞 줄·스킬 사본을 그 태그 판으로 바꾼다. `.claude/settings.json`은 `fix-settings`와 같이 고친다. ops 프로필을 켰으면 `docs/agents/ops.md`를 그 태그의 문구로 다시 쓰고 `뺀 도구:` 줄은 그대로 둔다. 그 파일이 지금 판의 문구와 다르면 쓰기 전에 멈춘다. github 프로필의 workflow 사본은 지금 판의 원본과 같을 때만 그 태그 판으로 바꾼다. 다르면 그대로 두고, 새 판에서 원본이 바뀌었으면 이름을 출력한다. 시작 파일은 건드리지 않는다. 관리 블록을 고쳐 두었으면 diff를 출력하고 멈춘다. `gh`로 태그를 읽는다. `--worktree`는 repo-baseline 자신의 릴리스 PR용이다. 태그 대신 그 클론의 작업 트리 파일로 맞추고, origin이 repo-baseline이고 `baseline.py`의 `VERSION`이 태그 판일 때만 쓴다 |
| `check` | 관리 파일·블록·`.gitattributes` 맨 앞 줄이 이 판과 같은지, `AGENTS.md` 명령 칸이 `.baseline/commands.json`과 같은지, `.gitignore`가 비밀값 파일을 무시하는지 본다. `.claude/settings.json`에 코어 deny 줄이 다 있고 v1 ask 21줄이 없는지, `origin`이 GitHub면 허용 훅에 `--repo`가 있는지 본다. 스킬 사본이 이 판의 해시와 같은지, 이 판의 사본에 없는 파일이 사본 폴더에 있지 않은지, `.agents/skills`가 `../.claude/skills`를 가리키는 symlink인지 본다. `.github/workflows/ci.yml`이 있으면 `check`를 돌리는 줄이 있는지 본다(파일이 없으면 건너뛴다). ops 프로필을 켰으면 `docs/agents/ops.md`도 본다 |
| `fix-settings` | `.claude/settings.json`에서 코어 deny가 대신하는 v1의 `gh api` ask 21줄(`baseline.py`의 `OLD_ASK`)을 지우고, 빠진 코어 deny 줄을 더하고, 훅 고정값을 사본의 해시로 바꾸고, `--repo`가 없으면 `origin`의 저장소로 채운다(있으면 그대로 둔다). 21줄은 프로젝트가 일부러 둔 것이어도 지운다(묻게 하려면 21줄과 다른 패턴을 쓴다). 다른 규칙은 그대로 둔다. 무언가 바꾸면 파일을 키 순서로 다시 쓴다 |
| `run verify` | 설치한 사본의 `run --help`에 verify가 없으면 개별 명령을 쓴다. 네 명령의 형식을 확인하고 check·test·build를 순서대로 실행한다. setup은 따로 실행한다. N/A는 건너뛰고 첫 실패에서 멈춘다 |
| `enqueue <PR> <리뷰한 head> --cloud` | [클라우드 실행 절차](WORKFLOW.md#맡긴-구현을-클라우드에서-끝내기). 설치한 사본의 `enqueue --help`에 `--cloud`가 있고 [큐 workflow와 토큰](docs/start.md#4-github)을 설정했을 때만 쓴다. `--cloud`가 없는 판에서는 `BASELINE_CLOUD`도 쓰지 않는다. 설치한 판이 해당 환경의 댓글 요청을 지원하지 않으면 큐 요청을 보류한다. 지원하는 새 판의 클라우드 세션에만 `BASELINE_CLOUD=1`을 설정한다. 이 값이 비어 있지 않거나 `CLAUDE_CODE_REMOTE=true`이면 옵션 없이도 댓글 경로를 쓰며 지목 병합은 거부한다. 다른 리뷰 명령의 API는 바꾸지 않는다 |
| `run <setup\|check\|test\|build>` | `commands.json`의 명령을 돌린다. `.mise.toml`에 판이 있으면 `mise exec`로 돈다 |
| `doctor` | 이 기기가 기준과 다른 곳(도구 판, WSL, 같은 이름 개인 스킬, `autoMode.environment`, `.mise.toml` 신뢰 등)과 고치는 명령을 출력한다 |
| `review-preflight <PR>` | GitHub REST와 `git`으로 PR의 등급(자동 병합·소유자 병합)과 이유, 필요한 리뷰, diff 명령을 출력한다 |
| `review-report <PR> --file <파일>` | 스레드 판정에 답하고 해결한 뒤 PR 본문의 Review 칸을 쓴다. 규칙은 POLICY §3에, 옵션과 도구별 주의점(Codex의 하위 에이전트 이름 등)은 아래 [review-report](#review-report)에 있다 |
| `review-status <PR>` | 읽기만 한다. 필수 CI, 열린 리뷰 스레드(첫 댓글 id, 경로·줄, 댓글 주소), Review 칸을 보여 주고 "병합 준비: 예/아니요/소유자 판단 대기"와 큐에 넣는 사람을 낸다. 작성자나 커밋 작성자의 계정을 `enqueue`가 받지 않거나 쓰기 권한을 조회하지 못하면 큐에 넣는 사람은 소유자다(Claude Code 클라우드는 권한을 조회하지 못하므로 확인하지 못했다고만 알리고 workflow가 판정한다). 글이 있는 봇 리뷰는 수와 주소만 알린다. 예가 아니면 종료 코드 1이다. `enqueue`와 같은 판정에 더해 닫힌·병합된·draft PR도 막는다. Claude Code 클라우드는 스레드를 프록시의 `ccr/` 경로로 읽는다 |
| `enqueue <PR> <리뷰한 head>` | 저장소 루트에서 `cd`·`&&` 없이 이 한 명령만 부른다(앞뒤에 붙이면 허용 훅이 맞지 않는다). 자동 병합 PR을 다시 확인하고(POLICY §5) 머지 큐에 넣는다. 소유자 병합 PR은 넣지 않는다. 지목 병합을 켠 저장소에서 소유자가 번호로 지시한 PR만 끝에 `--owner-instructed`를 붙여 넣는다(로컬만, POLICY §5). Claude Code 클라우드에서는 GraphQL이 막혀 [github/enqueue.yml](github/enqueue.yml) workflow에 `/enqueue` 댓글로 요청하고 그 답을 기다린다 |
| `unlabel <번호> <라벨>` | Issue·PR에서 라벨 하나를 뗀다. REST `DELETE repos/<저장소>/issues/<번호>/labels/<라벨>` 한 번만 부르고 저장소 라벨은 지우지 않는다. 붙어 있지 않으면 알리고 0으로 끝낸다. deny가 `gh api -X DELETE`를 막고 클라우드는 GraphQL(`gh issue edit --remove-label`)도 막아서, 라벨을 뗄 허용된 길은 이 명령이다 |
| `issue-view <번호>` | GitHub REST로 같은 저장소의 Issue 번호, 상태, 상태 라벨, 열린 차단 Issue 번호만 JSON으로 출력한다. 다른 저장소의 차단 관계나 읽기 실패는 종료 코드 2다. 제목·본문과 계획 필드는 출력하지 않는다 |
| `deny-check [--print-core]` | 사용자 설정을 바꾸지 않고 `~/.claude/settings.json`의 `permissions.deny`에서 빠진 코어 규칙 수를 본다. 모두 있으면 0, 누락은 1, 읽기·형식 오류는 2다. `--print-core`는 사용자 파일을 읽지 않고 이 판의 필수 규칙만 JSON으로 출력한다. 실제로 차단되는지는 별도로 확인한다 |
| `review-status --all` | 열린 PR을 draft까지 번호별로 한 번씩 조회한다. 단건 판정을 그대로 쓴다. 단건 종료 코드 중 가장 큰 값을 돌려준다(열린 PR이 없으면 0, 조회 오류는 2). PR 수에 비례해 API 호출이 늘어난다 |
| `budget` | `AGENTS.md`·`REVIEW.md`·`prompts/review.md` 크기를 공식 문서의 상한과 비교한다 |
| `skills-bump [--check]` | 스킬 출처마다 7일 지난 새 판으로 사본을 바꾼다. lock에 없는 새 스킬도 알린다. repo-baseline 전용 |
| `github <plan\|apply>` | 저장소 설정과 상태 라벨을 기준과 비교한다. `apply`는 소유자만 한다 |

### review-report

리뷰를 세는 규칙(지시문에 넣는 `코드 리뷰:`·`보안 리뷰:` 줄, `--no-record`를 주는 때)은 POLICY §3에 있다. 여기에는 명령을 쓰는 법과 도구마다 다른 점만 적는다.

- `--file`: 에이전트는 `git rev-parse --git-path baseline-review.md`가 가리키는 파일(git 폴더 안이라 커밋되지 않는다)에 쓰고 그 경로를 준다. 코어 훅은 `--file`로 이 파일만 허용한다. `--file -`이면 stdin에서 읽는다(사람이 쓴다).
- PR에서는 「등급」「버린 지적」「남은 지적」만 보이고 나머지는 「리뷰 기록」에 접는다.
- 소유자 병합 PR에서만 `--file` 대신 쓰는 옵션:
  - `--exception <SHA>=<까닭>`은 `재리뷰 예외:` 줄을 더한다(POLICY §5). 보고 전에 고친 커밋은 이 옵션 대신 `--file`의 글에 `재리뷰 예외: <SHA> <까닭>` 줄로 적는다.
  - `--owner-decision`은 남은 P1의 꼬리표를 `[소유자 판단] P1:`로 바꾼다(POLICY §3).
- `--no-record <까닭>`은 허용 훅 밖이라 권한 확인을 거친다.
- [Claude Code 클라우드](docs/environments.md#클라우드에서-이어-가기)는 GraphQL 대신 프록시의 `pulls/<번호>/ccr/` 경로를 쓰고, 스레드를 해결하지 못하면 답만 달고 알린다.

하위 에이전트의 실행 기록을 읽는 도구는 Claude Code, Codex, Antigravity, Cursor, Gemini CLI, Grok CLI다. 기록에 없는 값(Cursor의 모델, Gemini CLI·Grok CLI의 effort 등)은 `확인 못 함`으로 적는다. 도구마다 다른 점:

- Claude Code: fork는 기록의 `fork-context-ref` 줄로 구분해 세지 않는다. 문서에 없는 형식이라 Claude Code가 이 줄을 없애면 거르지 못한다(2.1.358의 기록, 2026-12-25 확인).
- Codex: 지시문을 암호화해 남기므로 하위 에이전트 이름을 `review_<40자 SHA>`(뒤에 `_spec`처럼 붙여도 된다), 보안 리뷰는 `security_<40자 SHA>`로 짓고 `fork_turns`를 `none`으로 준다. 주지 않으면 구현 대화를 물려받아 리뷰로 세지 않는다([소스](https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/core/src/tools/handlers/multi_agents_v2/spawn.rs), 2026-12-25 확인).
- Gemini CLI: 셸에 세션 ID를 주지 않으므로 명령을 돌리는 폴더나 그 위 폴더에서 연 세션의 기록을 모두 본다. 다른 폴더에서 연 세션의 리뷰는 찾지 못한다([소스](https://github.com/google-gemini/gemini-cli/blob/v0.74.1/packages/core/src/services/shellExecutionService.ts), 2026-12-25 확인).
- Antigravity, Cursor, Gemini CLI: 기록에서 fork를 거르지 않는다(구분할 수 있는지 확인하지 않았다).

## 코어와 프로필

코어는 `AGENTS.md`·`REVIEW.md`(관리 블록), `CLAUDE.md`(`@AGENTS.md` 한 줄), PR 템플릿, `.gitattributes`(맨 앞 줄만 관리), `.mise.toml`, Stop 훅과 `baseline.py` 명령 허용 훅(`enqueue`, 읽기·PR 댓글 명령, `unlabel`, POLICY §5), Matt 스킬 설정 `docs/agents/`(`issue-tracker.md`·`domain.md`·`triage-labels.md`는 시작 파일, `LICENSE`는 관리 파일), 판을 고정한 스킬 사본 `.claude/skills/`와 그 symlink `.agents/skills`, 스킬이 띄우는 에이전트 사본 `.claude/agents/`, `.baseline/`이다. 파일마다 저장소가 고칠 수 있는 범위는 [GLOSSARY.md](GLOSSARY.md)(관리 파일, 관리 블록, 시작 파일, 앞줄 관리 파일)에 있다. 단계별로 쓰는 스킬은 [WORKFLOW.md](WORKFLOW.md), 스킬 사본을 갱신하는 법은 [docs/skills.md](docs/skills.md), 도구와 실행 위치마다 적용되는 것은 [docs/environments.md](docs/environments.md)에 있다.

| 층 | 프로필 | 언제 켜는가 |
| --- | --- | --- |
| 기본 | [github](github/) | GitHub에 올리면 켠다. POLICY §5가 조직 소유 공개 저장소, 브랜치 보호, 필수 CI, 머지 큐를 요구한다 |
| 기본 | [ops](ops/) | 배포해서 사람이 쓰는 앱이면 켠다. 빼는 도구만 이유와 함께 적는다 |
| 선택 | [team](team/) | 쓰기 권한이 있는 사람이 둘 이상이면 켠다. CODEOWNERS와 사람 승인 |

구현은 `/implement #<Issue>`(Issue 없이 해도 되는 일은 POLICY §8)로 하고 그 안에서 `code-review`가 돈다. 등급은 둘이고 `review-preflight`가 정한다(POLICY §3). 자동 병합(문서, 에셋, upgrade·Dependabot 예외, `상시 지시(자동 병합)` 줄로 켠 저장소의 작은 코드 PR)은 에이전트가 `enqueue`로 넣는다. 소유자 병합(그 밖의 모두)은 [prompts/review.md](prompts/review.md)로 보안 리뷰를 한 번 더 한 뒤 소유자가 diff를 읽고 넣는다(켠 저장소의 지목 병합은 POLICY §5). 같은 지적이 반복되면 [prompts/retro.md](prompts/retro.md)를 실행한다. 병합된 소유자 병합 PR은 매달 [prompts/sampling.md](prompts/sampling.md)로 표본을 다시 리뷰한다. 에이전트가 앱을 직접 띄워 보고 눌러 볼 수 있게 하려면 [prompts/app-drive.md](prompts/app-drive.md)를 첨부한다.

## 적용 중인 프로젝트

아래 다섯 곳과 이 저장소가 v2 코어를 쓴다(2026-12-25에 다섯 곳 모두 v2.15.2 upgrade PR이 병합된 것을 확인). 판 올리기는 저장소마다 `upgrade` PR 하나다.

| 프로젝트 | 저장소 | 옮긴 Issue |
| --- | --- | --- |
| answer-desk | `minjunkim-labs/answer-desk` | #186 |
| portfolio | `minjunkim-labs/portfolio` | #193 |
| Runstir | `minjunkim-labs/mobile-runtime` | #194 |
| Smallnext | `minjunkim-labs/smallnext` | #195 |
| BGLike | `minjunkim-labs/BGLike` | #196 |

## 그 밖에

- 비밀값은 이 저장소에 두지 않는다. 보안 문제를 보고하는 방법은 [SECURITY.md](SECURITY.md)에, 에이전트 사고가 났을 때 소유자가 따를 순서는 [docs/incident.md](docs/incident.md)에 있다.
- 변경 기록: 태그마다 [docs/releases/](docs/releases/), 지난 태그 뒤 PR마다 `changelog.d/`(태그를 내면 비운다), 2026-11-17 전은 [CHANGELOG.md](CHANGELOG.md). 재설계 전 기록은 [CHANGELOG-2026.md](https://github.com/minjunkim-labs/repo-baseline/blob/c3f6d569871f51b83c1405dee34db6850a0b30e3/docs/archive/CHANGELOG-2026.md)(지운 보관 문서의 마지막 판).
