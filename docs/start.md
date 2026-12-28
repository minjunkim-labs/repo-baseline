# 시작

새 저장소는 `init`, 이미 있는 저장소는 `migrate`로 코어를 적용한다. 판 올리기는 `upgrade`다. `init`·`migrate`·`check`는 Python 3.9 이상의 `python3`만 있으면 된다. `upgrade`·`review-*`·`unlabel`·`enqueue`·`github`은 GitHub을 `gh`로 부르므로 로그인된 `gh`도 있어야 한다. `upgrade`가 repo-baseline 태그를 `gh`로 읽지 못하면(세션의 API 범위 밖이면) 공개 저장소를 익명 `git`으로 대신 읽는다(v2.8.4부터). 이 판의 사본부터 태그의 파일과 PR의 변경 경로·파일 내용은 `git`으로 한 번에 받는다. PR head의 파일은 REST 트리로 크기를 먼저 보고 1MiB를 넘으면 받지 않는다. PR의 커밋 목록(작성자·메시지)은 REST로 한 번에 읽는다. `git`으로 받지 못하면 전처럼 REST로 읽는다. 명령 표는 [README](../README.md#명령)에 있다.

## 0. 원본 받기

적용할 태그를 저장소 밖에 받는다. 공개 저장소라 인증이 필요 없다.

```bash
B="$(mktemp -d)/repo-baseline"
git clone --depth 1 --branch v2.17.0 https://github.com/minjunkim-labs/repo-baseline "$B"
```

아래 `B`는 이 클론이다. 고정 경로(`/tmp/repo-baseline` 등)에 이미 있는 폴더는 다른 판이거나 남이 만든 것일 수 있으니 쓰지 않는다.

GitHub 원격이 개인 계정에 있으면 1·2절보다 먼저 소유자가 [「조직 설정」](../github/README.md#조직-설정)대로 저장소를 조직으로 옮기고, 클론의 `origin`을 새 주소로 바꾼다. 이전하면 시크릿 스캔과 push 보호가 꺼지므로, 소유자가 push하기 전에 화면에서 다시 켠다. 머지 큐는 조직 소유 공개 저장소에서만 쓸 수 있다([POLICY](../POLICY.md) §5). `init`·`migrate`가 그때의 `origin`을 `.claude/settings.json` 허용 훅의 `--repo`에 쓰므로, 나중에 옮기면 소유자가 그 값을 확인하고 고친다(소유자 병합).

## 1. 새 저장소

프로젝트 루트에서 실행한다.

```bash
git rev-parse --git-dir >/dev/null 2>&1 || git init
python3 -I "$B/baseline.py" init .
python3 -I .baseline/baseline.py check
```

`init`은 코어 파일이 하나라도 이미 있으면 아무것도 쓰지 않고 멈춘다. 그때는 2절 `migrate`를 쓴다.

복사한 뒤 블록 밖의 칸을 채운다. 관리 블록(`<!-- baseline:start -->`부터 `<!-- baseline:end -->`까지)과 관리 파일은 고치지 않는다. 고치면 `check`가 실패한다. `docs/agents/`의 Matt 스킬 설정 세 파일(`issue-tracker.md`·`domain.md`·`triage-labels.md`)은 시작 파일이라 저장소에 맞게 고쳐도 된다. `.gitattributes`는 맨 앞의 `* text=auto eol=lf` 줄만 관리하니, 저장소의 규칙(binary, LFS)은 그 아래에 더한다. 관리 파일, 관리 블록, 시작 파일, 앞줄 관리 파일의 뜻은 [GLOSSARY.md](../GLOSSARY.md)에 있다.

- `AGENTS.md`: 제목과 한 줄 설명, 길잡이 표. 코드에서 알 수 없는 것만 쓴다. `budget`은 200줄 이상이면 실패한다.
- 명령 4칸(setup/check/test/build): `.baseline/commands.json`에 argv 배열로 쓴다. 셸 문법이 필요하면 `["sh", "-c", "..."]`로 쓰고, 없는 칸은 `"N/A: <이유>"`다. `AGENTS.md` 「명령」의 줄은 `check`가 출력하는 한 줄과 글자까지 같게 고친다. 각 명령을 `python3 -I .baseline/baseline.py run <이름>`으로 한 번씩 돌려 본다.
- `.mise.toml`: 툴체인 판(예: `node = "22.12.0"`). 판이 있으면 `run`이 `mise exec`로 돈다. mise가 다루지 못하는 도구는 `AGENTS.md` 길잡이에 판과 설치법을 쓴다.
- `REVIEW.md`: 「민감한 파일」(인증·결제·권한·migration·저장 형식 경로, [POLICY.md](../POLICY.md) §4). 「코딩 기준」과 「배운 규칙」은 비워 둔다.

## 2. 이미 있는 저장소

v1 소비 레포도 이 방법으로 옮긴다. 작업 브랜치에서 실행한다.

```bash
python3 -I "$B/baseline.py" migrate .
```

아무것도 쓰지 않고 세 가지를 출력한다.

- 충돌: `막힘`은 풀어야 `--apply`가 쓴다. `확인`은 사람이 볼 일이다(CI에서 `check`를 돌리게 고치기, 옛 hash-copy manifest 지우기, 도구별 지침 파일 옮기기 등).
- 계획: 새로 쓰거나 고칠 파일. `CLAUDE.md`의 내용은 `AGENTS.md` 블록 밖으로 옮기고 `CLAUDE.md`는 `@AGENTS.md` 한 줄이 된다.
  `AGENTS.md`에 `- 상시 지시:` 줄이 없으면 코어의 「병합」 절을 블록 앞에 더한다. `enqueue`는 base의 이 줄을 읽는다. 끄려면 병합 뒤 이 줄을 지운다.
- `commands.json` 초안: 기존 `AGENTS.md` 명령 칸에서 만든다. 사람이 확인한다.

막힘을 하나씩 푼 뒤 다시 돌린다. 어느 경우에도 프로젝트 내용을 옮기기 전에는 파일을 지우지 않는다. 옮길 곳이 분명하지 않으면 소유자에게 묻는다.

| 막힘 | 할 일 |
| --- | --- |
| `<파일>: 프로젝트 내용이 있다` (관리 파일 자리, 예: 고쳐 쓴 PR 템플릿) | 내용을 프로젝트의 다른 파일로 옮긴 뒤 그 파일을 지운다. `migrate`가 코어 판을 쓴다 |
| `AGENTS.md`·`REVIEW.md`: 관리 블록 표시가 하나씩 있어야 한다 | 파일을 지우지 않는다. 표시 줄(`<!-- baseline:start -->`, `<!-- baseline:end -->`)이 하나씩 짝을 이루게 고친다. 둘 다 지울 때는 표시 사이의 옛 관리 내용도 함께 지운다(프로젝트가 고친 내용이 있으면 먼저 블록 밖으로 옮긴다). 그래야 `migrate`가 파일 끝에 새 블록을 더할 때 옛 지시가 블록 밖에 남지 않는다 |
| `AGENTS.md`: 명령 칸이 관리 블록 안에 있다, 여러 줄이다, backtick이 없다 | 파일을 지우지 않는다. 명령 칸을 블록 밖 한 줄로, 명령은 backtick 안에 쓴다 |
| `CLAUDE.md`: 명령 칸이 있다, 관리 블록 표시가 있다 | 파일을 지우지 않는다. 명령 칸은 `AGENTS.md` 명령 칸으로 옮기고 표시 줄은 지운다. 나머지 내용은 `migrate`가 `AGENTS.md`로 옮긴다 |
| `.claude/skills/<이름>/`: 같은 이름 스킬이 있다 | 프로젝트 스킬이면 폴더 이름을 바꾼다. 아니면 지운다 |
| symlink, 폴더 자리에 파일, UTF-8이 아님, 크기 초과 | 출력이 가리키는 대로 고친다 |

시작 파일(`docs/agents/`의 `issue-tracker.md`·`domain.md`·`triage-labels.md`)은 막힘이 아니다. 있으면 그대로 두고, 코어 판과 다르다고 확인으로만 알린다. `.gitattributes`에 코어 줄이 없으면 맨 앞에 넣고, `git add --renormalize .`을 커밋하라고 알린다.

v1 `AGENTS.md`의 ops 블록(`<!-- repo-baseline:ops -->`)은 `migrate`가 따로 다루지 않는다. 블록이 든 절은 "관리 블록과 겹친다" 확인으로만 나온다. 그 절을 지울 때 v1 ops 블록도 지우고, [ops 프로필](../ops/README.md) 「켜기」로 다시 켠다.

막힘이 없으면 쓴다. `--apply`가 실패(종료 코드가 0이 아님)하면 그 뒤 일(옛 파일·CI 단계 지우기)은 하지 않는다. 파일은 하나씩 바꿔 쓰므로 일부만 써졌을 수 있고, `.baseline/`이 생겼으면 다음 `migrate`는 "이미 v2다"로 막는다. 적용 전 작업 트리가 깨끗했다면 `git status`로 `migrate`가 만든 변경을 보고, 고친 파일은 `git restore`로 되돌리고 새로 생긴 파일(`.baseline/` 포함)은 지운 뒤 다시 `--apply`한다. 깨끗하지 않았다면 소유자에게 묻는다.

```bash
python3 -I "$B/baseline.py" migrate . --apply
python3 -I .baseline/baseline.py check
```

`check`가 실패하면 출력이 가리키는 파일을 고친다. 대개 `commands.json` 초안과 `AGENTS.md` 명령 칸이 어긋난 경우다. 기존 `.claude/settings.json`에 코어 deny가 빠졌거나 v1 ask 21줄 가운데 남은 것이 있거나 허용 훅에 `--repo`가 없으면 `python3 -I .baseline/baseline.py fix-settings`를 돌린다. 그 뒤 1절의 칸 채우기를 확인한다.

## 3. 확인

```bash
python3 -I .baseline/baseline.py check
python3 -I .baseline/baseline.py run test
python3 -I .baseline/baseline.py budget
python3 -I .baseline/baseline.py doctor
```

- `check`·`budget`은 `통과`나 상한 안의 크기를 출력해야 한다.
- `doctor`는 저장소가 아니라 이 기기를 본다. 문제마다 고치는 명령을 출력한다. 개인 설정을 바꾸는 명령(예: 같은 이름의 개인 스킬 지우기)은 소유자가 정한다. 다른 기기에서 다시 돌릴 때마다 본다.
- `.gitignore`가 `.env`·`.env.*`·키 파일을 무시하는지는 `check`가 본다. `init`·`migrate`가 그 줄을 더하므로, 실패하면 누가 줄을 지운 것이다.

## 4. GitHub

원격이 GitHub이면 [github 프로필](../github/README.md)을 켠다.

- [github/ci.yml](../github/ci.yml)을 `.github/workflows/ci.yml`로 복사한다. ubuntu에서(`main` push는 macOS에서도) `run setup`, `check`, `budget`, `run check`, `run test`를 돌린다. macOS에서 돌거나 배포하는 제품이면 `matrix.os`의 조건을 바꿔 PR에서도 macOS를 돌린다. 그 밖에는 고칠 칸이 없다. 기존 CI workflow가 있으면 덮어쓰지 않고, 그 workflow에 `check`를 돌리는 단계를 합친다.
- 설치한 판이 해당 클라우드의 [댓글 요청 경로](environments.md#클라우드에서-이어-가기)를 지원하는지 먼저 확인한다. 지원하지 않으면 큐 요청을 보류한다. 지원하는 환경에서 자동 병합 PR을 큐에 넣으려면 [github/enqueue.yml](../github/enqueue.yml)을 `.github/workflows/enqueue.yml`로 복사한다(workflow 권한을 바꾸므로 소유자가 병합한다). 댓글 경로의 `enqueue`는 그 파일이 없으면 요청을 보내지 않는다. [github/README.md](../github/README.md) 「큐 토큰」대로 App 변수·Secret도 넣는다. 없으면 workflow가 큐에 넣지 않고 `error`로 답한다.
- `.github/repository-settings.json`에 저장소마다 다른 값만 쓴다.
- 소유자가 최신 기본 브랜치에서 `python3 -I .baseline/baseline.py github plan`을 읽고 `github apply`로 적용한다. 에이전트는 `apply`를 돌리지 않는다.
- Dependabot, `SECURITY.md`, `merge-queue-dequeued.yml`, `rerun-unacquired.yml`(서버를 못 받는 일이 있는 저장소만), `main-ci-alert.yml`(`main` push에서 CI를 돌리는 저장소만), `ISSUE_TEMPLATE/bug.yml`, `.coderabbit.yaml`·`.gemini/config.yaml`(그 앱을 설치한 저장소만)은 [github 프로필](../github/README.md)의 표가 가리키는 파일을 복사한다.

배포하는 앱이면 [ops 프로필](../ops/README.md), 쓰기 권한자가 둘 이상이면 [team 프로필](../team/README.md)을 켠다.

## 5. 첫 PR

본문은 `.github/pull_request_template.md` 양식이다. Summary는 몇 줄로 쓰고 완료 기준과 깨지면 안 되는 것을 넣는다([POLICY](../POLICY.md) §2). 한국어 본문은 `fluent-korean`, 영어 본문은 `asd-ste-lite` 스킬이 있으면 그 기준으로 쓴다. Evidence에는 마지막 head에서 돌린 3절 명령의 실제 출력을 한 번만 붙인다. 리뷰어가 열 수 있는 근거만 쓴다(로컬 경로는 쓰지 않는다). 「실행 확인」은 [POLICY](../POLICY.md) §2에 따라 쓴다. 「막힌 곳」에는 작업하다 오래 걸렸거나 없어서 찾아야 한 정보·명령을 쓰고, 없으면 그 줄을 지운다. 「확인하지 않은 것」에는 실행하거나 보지 못한 범위를 쓰고, 없으면 `없음`이다.

코어는 `.baseline/`과 에이전트 설정 폴더(`.claude/`)를 더하므로 이 PR은 소유자 병합이다. `code-review`를 돌린 뒤 새 컨텍스트에서 [prompts/review.md](../prompts/review.md)로 보안 리뷰를 하고, 소유자가 diff를 읽고 병합한다(POLICY §3). 등급은 `review-preflight`가 정한다.

## 6. 매일 쓰는 법

일을 맡길 때 상황에 맞는 스킬 하나를 `/이름`으로 부른다. 전체 표는 [WORKFLOW.md](../WORKFLOW.md) 「단계별 스킬」에 있다.

| 상황 | 부를 것 |
| --- | --- |
| 지금 세션이 PR 하나로 끝내는 일 | `/implement <할 일>`, Issue가 있으면 `/implement #<Issue>` |
| 무엇을 만들지 모호한 일 | `/grill-with-docs`로 정한 뒤 `/implement` |
| 정한 내용을 여러 티켓으로 나눌 일 | `/to-spec`, 그다음 `/to-tickets`. 그 뒤 티켓마다 PR을 열려면 `/implement #<티켓>`, PR 하나로 모두 하려면 `/implement-spec` |
| 세션 하나로 계획을 다 세울 수 없는 일 | `/wayfinder` |
| 버그 | 증상을 말한다. 에이전트가 `diagnosing-bugs`로 원인부터 찾는다. 스킬을 쓰지 않으면 이름을 대어 시킨다 |
| 세션을 돌아볼 때 | `/retro` |

`/implement`를 부르면 에이전트가 `tdd`로 만들고, `code-review`를 돌리고, PR을 열고, Review 칸을 쓴다. 소유자 병합 PR이면 보안 리뷰도 한다. `review-status`가 "병합 준비: 예"를 내면 등급에 따라 병합한다([POLICY](../POLICY.md) §3).

- 자동 병합: 에이전트가 `enqueue`로 큐에 넣는다. 클라우드에서는 [4절](#4-github)의 workflow와 큐 토큰이 필요하다. 설치한 사본에서 `python3 -I .baseline/baseline.py enqueue --help`에 `--cloud`가 있을 때만 [클라우드 실행 절차](../WORKFLOW.md#맡긴-구현을-클라우드에서-끝내기)의 `--cloud`와 `BASELINE_CLOUD`를 쓴다. 없으면 설치한 태그의 안내를 따른다. 그 판이 해당 환경을 지원하지 않으면 큐 요청을 보류한다.
- 소유자 병합: 에이전트가 알린다. 소유자가 diff를 읽고 GitHub 화면에서 큐에 넣는다. 지목 병합을 켠 저장소에서는 소유자가 PR 번호로 병합을 지시하면 로컬 에이전트가 넣는다(POLICY §5).

pstack 스킬은 필요할 때만 사람이 부른다. 처음 쓰기 전에 [WORKFLOW.md](../WORKFLOW.md) 「pstack 절」을 `AGENTS.md`의 관리 블록 밖에 붙인다.

- `/how`, `/why`: 코드가 어떻게 도는지, 왜 그렇게 됐는지 알고 싶을 때
- `/blast-radius`, `/interrogate`: PR의 영향 범위나 보안을 더 보고 싶을 때. POLICY §3의 리뷰를 대신하지 않는다
- `/create-verification-skill`: 앱을 돌려 확인하는 절차를 프로젝트 스킬로 남길 때

### 작업을 맡기는 예

어떤 결과를 원하는지, 그 결과로 무엇이 달라지길 바라는지, 바뀌면 안 되는 동작을 먼저 적는다. 구현 방법을 제시할 때는 반드시 지켜야 하는 조건과 더 나은 방법이 있으면 바꿔도 되는 제안을 구분한다.

아래는 간헐적으로 실패하는 CI를 **조사만** 맡기는 예다. 작업에 필요한 내용만 골라 쓴다.

```text
같은 커밋에서 CI가 가끔 실패하는 조건을 찾아 줘.
코드와 설정은 바꾸지 마.
실패한 실행과 성공한 실행의 로그에서 환경과 테스트 순서를 비교해 줘.
같은 조건에서 같은 오류가 나는지 확인해 줘.
로그를 읽을 수 없거나 로컬에서 세 번 시도해도 재현되지 않으면 멈춰 줘.
재현 절차와 관찰한 결과를 적고, 추정과 확인하지 못한 부분은 구분해 줘.
```

구현까지 맡길 때는 위 조사 요청 대신 다음처럼 쓴다.

- 버그 수정 예시 — “같은 파일을 두 번 올리면 두 번째 업로드가 실패해. 기존 파일은 보존하면서 고쳐 줘. 같은 입력으로 수정 전 실패와 수정 후 통과를 보여 줘.”
- 성능 개선 예시 — “목록을 여는 시간을 줄여 줘. 같은 환경과 입력에서 전후 시간을 재고 목록의 내용과 순서가 같은지 확인해 줘.”

클라우드에서 리뷰나 큐 요청이 막히면 [실행 위치별 안내](environments.md#클라우드에서-이어-가기)를 따른다.

## 판 올리기

새 태그가 나오면 소비 레포에서 실행한다. 태그는 로그인된 `gh`로 GitHub REST에서 읽는다. 읽지 못하면(세션의 API 범위 밖이면) 익명 `git`으로 대신 읽는다(v2.8.4부터). 이 판의 사본부터 태그의 파일은 `git`으로 한 번에 받는다(그 전 사본은 파일마다 REST로 읽는다).

지금 판과 새 판 사이 태그의 [릴리스 노트](releases/)를 읽는다. 노트에서 판을 올리기 전에 하라고 한 일을 먼저 한다. 그 뒤 아래 명령을 실행한다.

```bash
python3 -I .baseline/baseline.py upgrade v<X.Y.Z>
```

`upgrade`가 성공하면 릴리스 노트의 나머지 작업을 하고 `python3 -I .baseline/baseline.py check`를 돌린다.

- 관리 블록을 고쳐 두었으면 아무것도 쓰지 않고 diff를 출력한 뒤 멈춘다. 그 수정을 repo-baseline에 반영할지 소유자에게 묻는다.
- `.gitattributes`는 맨 앞 줄만 바뀐다. 그 줄이 없으면 쓰기 전에 멈춘다. 시작 파일은 건드리지 않는다.
- ops를 켰으면 `docs/agents/ops.md`를 새 판의 문구로 다시 쓰고 `뺀 도구:` 줄과 이유는 그대로 둔다. 그 파일이 지금 판의 문구와 다르면 쓰기 전에 멈춘다. 이 동작이 없는 옛 사본이 upgrade를 돌리면 이 파일은 그대로라서, 새 판 문구로 손으로 고친다. 그 PR은 upgrade 예외가 아니다.
- `.claude/settings.json`은 훅 고정값을 바꾸고, 허용 훅에 `--repo`가 없으면 `origin`에서 채우고(있으면 그대로 둔다), v1 ask 21줄을 지우고, 빠진 코어 deny 줄을 더한다. 옛 사본은 `--repo`를 쓰지 않는다. 옛 사본이 upgrade를 돌려 `check`가 settings.json을 지적하면 같은 브랜치에서 `python3 -I .baseline/baseline.py fix-settings`를 돌린다. 그러면 옛 사본이 쓴 것과 달라져 그 PR은 upgrade 예외가 아니다.
- github 프로필의 workflow 사본(`.github/workflows/`의 `ci.yml`·`enqueue.yml`·`main-ci-alert.yml`·`merge-queue-dequeued.yml`·`rerun-unacquired.yml`)은 지금 판의 원본과 바이트가 같을 때만 새 판으로 바꾼다. 다르면(손으로 고쳤으면) 그대로 두고, 새 판에서 원본이 바뀌었으면 이름을 출력한다. 그 사본은 손으로 맞춘다. 지금 판에 없던 이름이면 저장소가 만든 파일일 수 있으니 그대로 써도 된다. 사본이 없으면 만들지 않는다. 이 동작이 없는 옛 사본이 upgrade를 돌리면 workflow는 그대로라서, 지금처럼 손으로 복사한다.
- 관리 바이트 변경, `upgrade`가 다시 쓴 `docs/agents/ops.md`, POLICY §3의 조건에 맞는 에이전트 사본 삭제만 담은 PR은 `review-preflight`가 upgrade 예외로 판정해 자동 병합으로 본다. 손으로 다른 파일도 고쳤거나 `upgrade`가 workflow 사본을 바꿨으면 예외가 아니고 소유자 병합이다(POLICY §9).
