# repo-baseline

1인·소규모 팀이 언어·스택·에이전트 도구(어떤 코딩 에이전트든)와 관계없이 바로 안전하게 개발을 시작하게 하는 최소 기준이다.
규칙은 [POLICY.md](POLICY.md)다. 도구는 표준 라이브러리만 쓰는 `baseline.py` 하나다(Python 3.9 이상). 코어(`core/`)를 저장소에 복사하고, 복사한 파일이 그 판과 같은지 `check`가 본다.

## 시작

- 새 저장소: `python3 -I <repo-baseline 클론>/baseline.py init .`
- 이미 있는 저장소(v1 소비 레포 포함): `python3 -I <repo-baseline 클론>/baseline.py migrate .`로 충돌과 계획을 보고, 막힘을 푼 뒤 `--apply`.
- 판 올리기: [릴리스 노트](docs/releases/)에서 판을 올리기 전에 할 일을 먼저 한 뒤 `python3 -I .baseline/baseline.py upgrade v<X.Y.Z>`.

순서와 확인 명령은 [docs/start.md](docs/start.md)에 있다. 에이전트에게 맡기려면 [prompts/setup.md](prompts/setup.md) 하나를 첨부한다.

## 명령

소비 레포에서는 고정한 사본 `.baseline/baseline.py`로 부른다: `python3 -I .baseline/baseline.py <명령>`. `init`·`migrate`는 아직 사본이 없으므로 repo-baseline 클론의 `baseline.py`로 부른다. `upgrade`·`review-*`·`cross-review`·`bot-review`·`unlabel`·`enqueue`·`github`은 GitHub을 `gh`로 부르므로 로그인된 `gh`도 있어야 한다. `upgrade`가 repo-baseline 태그를 `gh`로 읽지 못하면(세션의 API 범위 밖이면) 공개 저장소를 익명 `git`으로(v2.8.4부터) 읽어 대신한다. 이 판의 사본부터 태그의 파일과 PR의 변경 경로·파일 내용은 `git`으로 한 번에 받는다. PR head의 파일은 REST 트리로 크기를 먼저 보고 1MiB를 넘으면 받지 않는다. PR의 커밋 목록(작성자·메시지)은 REST로 한 번에 읽는다. `git`으로 받지 못하면 전처럼 REST로 읽는다.

| 명령 | 하는 일 |
| --- | --- |
| `init <경로>` | 빈 저장소에 코어를 복사하고 `.gitignore`에 비밀값 줄을 더한다. 코어 파일이 하나라도 있으면 아무것도 쓰지 않고 `migrate`를 가리킨다 |
| `migrate <경로> [--apply]` | 기존 저장소의 충돌(막힘·확인), 쓸 계획, `commands.json` 초안을 출력한다. 막힘이 없을 때만 `--apply`가 쓴다 |
| `upgrade <태그>` | 관리 블록·관리 파일·`.gitattributes` 맨 앞 줄·스킬 사본을 그 태그 판으로 바꾼다. `.claude/settings.json`은 `fix-settings`와 같이 고친다. ops 프로필을 켰으면 `docs/agents/ops.md`를 그 태그의 문구로 다시 쓰고 `뺀 도구:` 줄은 그대로 둔다. 그 파일이 지금 판의 문구와 다르면 쓰기 전에 멈춘다. github 프로필의 workflow 사본은 지금 판의 원본과 같을 때만 그 태그 판으로 바꾸고, 다르면 이름을 출력하고 그대로 둔다. 시작 파일은 건드리지 않는다. 관리 블록을 고쳐 두었으면 diff를 출력하고 멈춘다. `gh`로 태그를 읽는다. `--worktree`는 repo-baseline 자신의 릴리스 PR용이다: 태그 대신 그 클론의 작업 트리 파일로 맞추고, origin이 repo-baseline이고 `baseline.py`의 `VERSION`이 태그 판일 때만 쓴다 |
| `check` | 관리 파일·블록·`.gitattributes` 맨 앞 줄이 이 판과 같은지, `AGENTS.md` 명령 칸이 `.baseline/commands.json`과 같은지, `.gitignore`가 비밀값 파일을 무시하는지, `.coderabbit.yaml`이 있으면 `reviews.auto_review.enabled`가 `false`인지, `.claude/settings.json`에 코어 deny 줄이 다 있고 v1 ask 21줄이 없고 `origin`이 GitHub면 허용 훅에 `--repo`가 있는지, 스킬 사본이 이 판의 해시와 같고 사본 폴더에 없는 파일이 없는지, `.agents/skills`가 `../.claude/skills`를 가리키는 symlink인지, `.github/workflows/ci.yml`이 있으면 `check`를 도는 줄이 있는지(없으면 건너뛴다) 본다. ops 프로필을 켰으면 `docs/agents/ops.md`도 본다 |
| `fix-settings` | `.claude/settings.json`에서 코어 deny가 대신하는 v1의 `gh api` ask 21줄(`baseline.py`의 `OLD_ASK`)을 지우고, 빠진 코어 deny 줄을 더하고, 훅 고정값을 사본의 해시로 바꾸고, `--repo`가 없으면 `origin`의 저장소로 채운다(있으면 그대로 둔다). 21줄은 프로젝트가 일부러 둔 것이어도 지운다(묻게 하려면 21줄과 다른 패턴을 쓴다). 다른 규칙은 그대로 둔다. 무언가 바꾸면 파일을 키 순서로 다시 쓴다 |
| `run <setup\|check\|test\|build>` | `commands.json`의 명령을 돌린다. `.mise.toml`에 판이 있으면 `mise exec`로 돈다 |
| `doctor` | 이 기기가 기준과 다른 곳(도구 판, WSL, 같은 이름 개인 스킬, `autoMode.environment`, `.mise.toml` 신뢰 등)과 고치는 명령을 출력한다 |
| `review-preflight <PR>` | GitHub REST와 `git`으로 PR의 리뷰 등급(문서·쉬움·일반·어려움)과 이유, 리뷰 층(모델 층·effort), diff 명령을 출력한다 |
| `review-report <PR> --file <파일>` | 리뷰어가 스레드 판정에 답하고 해결하고 PR 본문의 Review 칸을 쓴다. `--file -`이면 stdin에서 읽는다(사람이 쓴다). 에이전트는 `git rev-parse --git-path baseline-review.md`가 가리키는 파일(git 폴더 안이라 커밋되지 않는다)에 쓰고 그 경로를 준다. 코어 훅은 `--file`로 이 파일만 허용한다. Claude Code에서 `.git`은 보호 경로라 이 파일을 쓸 때 default·acceptEdits 모드는 따로 묻는다(POLICY §5). 리뷰어가 쓸 수 없으면 PR을 연 세션이 리뷰어의 보고를 이 명령으로 옮기고, 리뷰어가 판정하지 않고 남긴 지적도 PR을 연 세션이 이 명령으로 답한다(POLICY §3). 어려움 PR에서 리뷰한 head 뒤 커밋이 POLICY §5의 재리뷰 예외이면 `--file` 대신 `--exception <SHA>=<까닭>`(PR 자신의 커밋마다)으로 리뷰어가 쓴 칸은 두고 `재리뷰 예외:` 줄만 더한다. 리뷰한 head와 지금 head에서 PR 자신의 변경(base 대비 diff)이 바이트까지 같고 그사이 base가 PR 파일을 건드리지 않았으면(base를 merge만 함) 이 줄 없이 지금 head를 리뷰한 것으로 본다. Review 칸은 「등급」「남은 지적」만 보이고 나머지는 `<details>` 「리뷰 기록」에 접어 쓴다. 어려움 PR에서 라운드 상한 뒤 소유자가 정할 P1이 남았으면 `--owner-decision`으로 리뷰어가 쓴 칸은 두고 「남은 지적」의 `[Spec\|Standards] P1:` 꼬리표만 `[소유자 판단] P1:`로 바꾼다(`--exception`과 함께 쓸 수 있다). 클라우드는 GraphQL 대신 프록시가 여는 `pulls/<번호>/ccr/` 경로를 쓴다. 스레드 읽기는 2026-11-27에 응답을 확인했고, 해결(`POST .../ccr/comments/<id>/resolve`)은 호출해 보지 않은 가정이다(경로 이름은 프록시가 GraphQL을 거절할 때 알려 준 안내문 출처). 해결 뒤 스레드 목록을 다시 읽어 확인하고, 안 되면 답만 달고 알린다 |
| `review-status <PR>` | 읽기만 한다. 그 PR의 필수 CI, CodeRabbit check, 열린 리뷰 스레드(첫 댓글 id, 경로·줄, 댓글 주소), 등급별 Review 칸을 한 번에 보여 주고 "병합 준비: 예/아니요/소유자 판단 대기"를 낸다. 소유자 판단 대기는 어려움 PR에 `[소유자 판단] P1` 항목만 남았을 때다(POLICY §3). 아니요·소유자 판단 대기면 종료 코드 1이다. 봇 리뷰는 시작한 지 15분 안일 때만 기다리고, 실패하거나 없으면 막지 않는다(건너뜀과 neutral(`리뷰 없음`, 한도 초과일 때 봤다)은 통과가 아니다. base에 `.coderabbit.yaml`이 있는 어려움 PR에서 봇이 돌지 않았고 요청 댓글도 없으면 막는다). 사람의 변경 요청, 한 PR에 센 다른 모델 패밀리 리뷰 앱이 둘 이상(앞 head에서 끝났거나 30분 안인 앱도 센다. 그 상태는 알림으로 보여 준다), 어려움 PR에서 「리뷰한 모델」의 패밀리가 구현자 패밀리(구현 커밋 trailer, POLICY §3) 가운데 하나인데 센 리뷰 앱도 「다른 회사 모델 리뷰 없음: <이유>」도 없는 경우(패밀리를 알 수 없으면 알림만 낸다. 그 줄이 있는데 부르지 않은 앱이 있으면 알림으로 보여 준다), 닫힌·병합된·draft PR, base가 바뀐 경우도 막는다. 클라우드는 스레드를 프록시의 `ccr/` 경로로 읽는다 |
| `cross-review <PR> --app <앱> --why <까닭>` | 일반·어려움 PR head에 PR을 연 세션이 고른 다른 모델 패밀리 리뷰 앱(claude·codex·gemini·cursor)의 트리거 댓글 하나를 단다. 앱을 고르지 않고 검사한다: 등급, 구현 커밋 trailer의 모델 이름·세션 링크로 본 구현자 패밀리와 다름(리뷰어 수정 커밋은 POLICY §3에 따라 뺀다. 모델 표시가 없는 구현 커밋이 하나라도 있으면 거절. 그 커밋을 모두 사람이 썼으면 `--implementer human`), 고정 우선순위(claude → codex → gemini → cursor. 일반은 claude를 뺀다)의 첫 앱일 것(구현자 패밀리의 앱과 이 PR에서 실패한 앱은 건너뜀. 30분 넘게 답이 없으면 실패), PR마다 앱 하나(어려움은 앞 head에서 끝났거나 30분 안인 앱도 센다. 일반은 새 head에서 최대 3라운드까지 다시 부를 수 있다. 실패한 앱은 세지 않음), effort(받는 앱만, 최상위 제외. Bugbot은 높음→`default`, 보통→`low`), Bugbot은 PR 작성자가 트리거를 다는 gh 계정일 때만. `--effort`는 숨은 표시에 적힐 뿐 앱의 effort를 바꾸지 않으니 앱 설정과 같게 준다. `--dry-run`은 달지 않고 출력한다(POLICY §3) |
| `bot-review <PR>` | 일반·어려움 PR에 리뷰 봇 요청 댓글 `@coderabbitai review` 한 줄을 단다. 일반·어려움이 아니면 거절하고, 쓰기 권한자(`author_association`이 OWNER·MEMBER·COLLABORATOR)의 요청이 이미 있으면 달지 않는다. PR마다 한 번이다(POLICY §3) |
| `enqueue <PR> <리뷰한 head>` | 저장소 루트에서 `cd`·`&&` 없이 이 한 명령만 부른다(앞뒤에 붙이면 허용 훅이 맞지 않는다). 문서·쉬움 PR과 조건을 채운 일반 PR(켠 저장소만, POLICY §3)을 다시 확인하고(PR 본문의 「완료 기준」·「실행 확인」 칸이 비었으면 거부한다(upgrade·Dependabot 예외 PR은 빼고). `review-status`도 같은 판정이다) 머지 큐에 넣는다. 어려움 PR은 넣지 않는다. 쉬움 PR의 리뷰한 head 뒤 커밋이 문서만 바꿨거나 PR 자신의 변경이 같으면 지금 head를 준다(POLICY §5). 클라우드에서는 GraphQL이 막혀 [github/enqueue.yml](github/enqueue.yml) workflow에 `/enqueue` 댓글로 요청하고 그 답을 기다린다 |
| `unlabel <번호> <라벨>` | Issue·PR에서 라벨 하나를 뗀다. REST `DELETE repos/<저장소>/issues/<번호>/labels/<라벨>` 한 번만 부르고 저장소 라벨은 지우지 않는다. 붙어 있지 않으면 알리고 0으로 끝낸다. deny가 `gh api -X DELETE`를 막고 클라우드는 GraphQL(`gh issue edit --remove-label`)도 막아서, 라벨을 뗄 허용된 길은 이 명령이다 |
| `budget` | `AGENTS.md`·`REVIEW.md`·`prompts/review.md` 크기를 공식 문서의 상한과 비교한다 |
| `skills-bump [--check]` | 스킬 출처마다 7일 지난 새 판으로 사본을 바꾼다. lock에 없는 새 스킬도 알린다. repo-baseline 전용 |
| `github <plan\|apply>` | 저장소 설정과 상태 라벨을 기준과 비교한다. `apply`는 소유자만 한다 |

## 코어와 프로필

코어는 `AGENTS.md`·`REVIEW.md`(관리 블록), `CLAUDE.md`(`@AGENTS.md` 한 줄), PR 템플릿, `.gitattributes`(맨 앞 줄만 관리), `.mise.toml`, Stop 훅과 `baseline.py` 명령 허용 훅(`enqueue`, 읽기·PR 댓글 명령, `unlabel`, POLICY §5), Matt 스킬 설정 `docs/agents/`(`issue-tracker.md`·`domain.md`·`triage-labels.md`는 시작 파일, `LICENSE`는 관리 파일), 판을 고정한 스킬 사본 `.claude/skills/`와 그 symlink `.agents/skills`, 스킬이 띄우는 에이전트 사본 `.claude/agents/`, `.baseline/`이다. 파일마다 저장소가 고칠 수 있는 범위는 [GLOSSARY.md](GLOSSARY.md)(관리 파일, 관리 블록, 시작 파일, 앞줄 관리 파일)에 있다. 단계별로 쓰는 스킬은 [WORKFLOW.md](WORKFLOW.md)에 있다.

| 층 | 프로필 | 언제 켜는가 |
| --- | --- | --- |
| 기본 | [github](github/) | GitHub에 올리면 켠다. POLICY §5가 조직 소유 공개 저장소, 브랜치 보호, 필수 CI, 머지 큐를 요구한다 |
| 기본 | [ops](ops/) | 배포해서 사람이 쓰는 앱이면 켠다. 빼는 도구만 이유와 함께 적는다 |
| 선택 | [team](team/) | 쓰기 권한이 있는 사람이 둘 이상이면 켠다. CODEOWNERS와 사람 승인 |

PR을 열면 [prompts/review.md](prompts/review.md)로 리뷰한다. 등급은 `review-preflight`가 정한다. 문서는 필수 CI만, 쉬움(마크업 문서·바이너리·생성 파일뿐인 PR)은 하위 에이전트 리뷰 한 번, 어려움(코드·설정·지침 파일을 바꾸는 PR 포함)은 새 세션 하나가 Spec·Standards와 보안 관점을 본 뒤 소유자가 병합한다. `AGENTS.md`의 `상시 지시(일반 등급)` 줄로 켠 저장소에서는 민감한 파일이 없는 작은 코드 PR이 일반이 되고, 어려움과 같은 리뷰를 거쳐 조건이 맞으면 에이전트가 큐에 넣는다. 어려움 리뷰어는 POLICY §3에 따라 층 표의 도구 우선순위에서 구현자와 다른 패밀리이면서 층 바닥을 지킬 수 있는 첫 도구로 띄운다. 다른 패밀리 도구가 모두 안 되거나, 층 표 또는 도구 우선순위가 없거나, 세션에서 다른 회사 도구를 실행할 수 없으면 같은 패밀리 리뷰어를 띄운다. 같은 지적이 반복되면 [prompts/retro.md](prompts/retro.md)를 실행한다. 병합된 어려움 PR은 매달 [prompts/sampling.md](prompts/sampling.md)로 표본을 다시 리뷰한다. 에이전트가 앱을 직접 띄워 보고 눌러 볼 수 있게 하려면 [prompts/app-drive.md](prompts/app-drive.md)를 첨부한다.

## 적용 중인 프로젝트

아래 다섯 곳과 이 저장소가 v2 코어를 쓴다(2026-11-27 확인). 판 올리기는 저장소마다 `upgrade` PR 하나다.

| 프로젝트 | 저장소 | 옮긴 Issue |
| --- | --- | --- |
| answer-desk | `minjunkim-labs/answer-desk` | #186 |
| portfolio | `minjunkim-labs/portfolio` | #193 |
| Runstir | `minjunkim-labs/mobile-runtime` | #194 |
| Smallnext | `minjunkim-labs/smallnext` | #195 |
| BGLike | `minjunkim-labs/BGLike` | #196 |

## 그 밖에

- 비밀값은 이 저장소에 두지 않는다. 보안 문제 보고는 [SECURITY.md](SECURITY.md), 에이전트 사고가 났을 때 소유자가 따를 순서는 [docs/incident.md](docs/incident.md).
- 변경 기록: 태그마다 [docs/releases/](docs/releases/), 지난 태그 뒤 PR마다 `changelog.d/`(태그를 내면 비운다), 2026-11-17 전은 [CHANGELOG.md](CHANGELOG.md). 재설계 전 기록은 [CHANGELOG-2026.md](https://github.com/minjunkim-labs/repo-baseline/blob/c3f6d569871f51b83c1405dee34db6850a0b30e3/docs/archive/CHANGELOG-2026.md)(지운 보관 문서의 마지막 판).
