# 셋업 프롬프트

이 파일 하나를 코딩 에이전트에게 첨부한다. 에이전트 도구(Claude Code·Codex·Cursor 등)는 무엇이든 된다.

---

이 저장소에 repo-baseline v2 코어를 적용해 줘. 절차는 원본의 `docs/start.md`를 따르고, 아래는 그 문서에 없는 에이전트의 규칙만 적었다. 끝나면 「완료 보고」 형식으로 보고해.

## 지킬 것

- 원본은 공개 저장소 `https://github.com/minjunkim-labs/repo-baseline`의 태그 `v2.18.0`(또는 소유자가 정한 더 새 태그)이다. 저장소 밖의 새 임시 폴더에 받는다: `B="$(mktemp -d)/repo-baseline" && git clone --depth 1 --branch v2.18.0 https://github.com/minjunkim-labs/repo-baseline "$B"`. 소유자가 더 새 태그를 정했으면 `--branch`의 값을 그 태그로 바꾼다. 아래 `B`는 이 클론이다. 이미 있는 폴더(예: `/tmp/repo-baseline`)를 원본으로 쓰지 않는다.
- 읽을 것은 원본의 `docs/start.md`, `POLICY.md`, (GitHub이면) `github/README.md`, (배포하는 앱이면) `ops/README.md`, (쓰기 권한자가 둘 이상이면) `team/README.md`뿐이다. 판 올리기면 지금 판과 새 판 사이의 `docs/releases/v*.md`도 읽는다. `github/README.md`가 가리키는 파일은 읽고 복사한다. 이름이 낯설면 `GLOSSARY.md`를 읽는다.
- 프로젝트 내용을 옮기기 전에는 어떤 파일도 지우지 않고, 관리 블록이 있는 파일(`AGENTS.md`, `REVIEW.md`)과 `CLAUDE.md`는 지우지 않는다. 옮길 곳이 분명하지 않으면 소유자에게 묻는다.
- 비밀값 파일(`.env*`, 키)을 읽거나 만들거나 커밋하지 않는다.
- `main`에 직접 push하지 않는다. `enqueue` 밖의 병합은 하지 않는다. 자동 병합 PR은 리뷰가 끝나면 로그인된 `gh`로 `python3 -I .baseline/baseline.py enqueue <PR> <리뷰한 head>`를 쓴다. 클라우드에서는 먼저 설치한 판의 `docs/start.md` 4절에 따라 큐 workflow와 토큰 설정 여부를 확인한다. `python3 -I .baseline/baseline.py enqueue --help`에 `--cloud`가 있을 때만 해당 옵션과 `BASELINE_CLOUD`를 쓴다. 없으면 설치한 판의 안내를 따른다. 지원하지 않는 환경에서는 큐 요청을 보류한다. 소유자 병합 PR은 소유자가 병합한다.
- 서버 쓰기(`github apply`, 브랜치 보호·저장소 설정)는 하지 않는다. 소유자가 자기 기기에서 한다. 브랜치 보호·ruleset·필수 check를 읽을 때도 `gh api .../protection`(deny가 막는다) 대신 `github plan`을 쓴다([docs/environments.md](https://github.com/minjunkim-labs/repo-baseline/blob/main/docs/environments.md) 「v2에 주는 뜻」).
- 개인 설정을 바꾸지 않는다. `doctor`가 출력한 고치는 명령 가운데 개인 설정을 바꾸는 것은 보고만 한다.
- 모르는 명령을 지어내지 않는다. 확인할 수 없으면 `N/A: <이유>` 또는 "확인하지 않음"으로 적는다.

## 0. 어느 경우인가

작업 브랜치를 만든 뒤 고른다.

- `.baseline/baseline.json`이 있으면 이미 v2다. 원본 `docs/start.md` 「판 올리기」를 한다(4절).
- 코어 파일(`AGENTS.md`, `REVIEW.md`, `CLAUDE.md`, `.gitattributes`, `.mise.toml`, `.github/pull_request_template.md`, `.claude/`, `docs/agents/`)이 하나도 없으면 새 저장소다. 원본 `docs/start.md` 1절을 한다(1절).
- 그 밖에는 이미 있는 저장소다. v1 소비 레포도 여기다. 원본 `docs/start.md` 2절을 한다(2절).

새 저장소나 이미 있는 저장소인데 GitHub 원격이 개인 계정에 있으면 `init`·`migrate` 전에 멈추고, 원본 `github/README.md` 「조직 설정」대로 저장소를 조직으로 옮겨 달라고 소유자에게 알린다. 에이전트는 이전 명령을 실행하지 않는다(이때는 코어 deny가 아직 없다). 소유자가 옮기고 시크릿 스캔과 push 보호를 다시 켰다고 하면, 클론의 `origin`을 새 주소로 바꾸고 이어서 한다.

## 1. 새 저장소

원본 `docs/start.md` 1절대로 `init`하고 블록 밖의 칸을 채운다. 칸을 채울 때 아래를 더 지킨다.

- `AGENTS.md`의 제목과 한 줄 설명은 README와 코드에서 읽는다.
- 명령 4칸은 빌드 파일(`package.json`, `Makefile`, `go.mod`, `Cargo.toml`, `pyproject.toml`, Gradle·Xcode 설정 등)에서 찾는다. 없거나 돌릴 수 없으면 `"N/A: <이유>"`로 쓴다. 포매터·린터를 새로 고르지 않는다. 새 도구는 제안으로 보고한다.
- `.mise.toml`에는 빌드 파일이나 CI가 정한 툴체인 판만 옮긴다. 정한 판이 없으면 비워 둔다.
- `REVIEW.md` 「민감한 파일」: 인증·결제·권한·migration·저장 형식 경로를 코드에서 찾는다. 저장 형식은 저장 파일·DB 스키마를 읽고 쓰는 코드와 그 버전 상수다(예: 세이브 파일의 `FORMAT_VERSION`). 찾은 경로는 소유자에게 먼저 보이고, 소유자가 고른 것만 백틱으로 감싼 glob(예: `` - `src/save/**` ``)으로 적는다. `review-preflight`는 백틱 안의 경로만 읽는다. 적은 경로를 바꾸는 PR은 소유자 병합이 된다. 소유자에게 물을 수 없으면 적지 않고 후보를 완료 보고 「소유자가 할 일」에 남긴다. 못 찾으면 "없음(확인한 범위: …)"으로 쓴다.

## 2. 이미 있는 저장소

원본 `docs/start.md` 2절대로 한다. 아래를 더 지킨다.

- 처음 돌린 `migrate .`의 출력(충돌, 계획, `commands.json` 초안)을 보고에 붙인다.
- 막힘이 남았거나 `--apply`가 실패(종료 코드가 0이 아님)하면 그 뒤 일을 하지 않고 멈춘 뒤, 남은 막힘이나 오류와 고친 것을 보고한다.
- `--apply` 뒤 `commands.json` 초안을 1절의 명령 4칸 기준으로 확인하고, 돌려 본 결과로 고친다.
- 확인 줄은 원본 `docs/start.md` 2절대로 처리한다. CI workflow는 3절에서 고친다. 옛 hash-copy manifest(`.github/repo-baseline.json`)는 그 check를 부르는 CI 단계와 함께 지운다. 도구별 지침 파일은 내용을 `AGENTS.md`로 옮기고 지운다. 관리 블록과 겹치는 절은 비교한 뒤 지운다.

## 3. 프로필

원본 `docs/start.md` 4절대로 켠다. 큐 토큰(App 변수·Secret), `github plan`·`github apply`는 소유자가 할 일로 보고에 적는다. ops는 SDK를 설치하지 않고, 켤지 애매하면 소유자에게 묻는다.

## 4. 판 올리기

원본 `docs/start.md` 「판 올리기」대로 한다. 지금 판은 `.baseline/baseline.json`의 `version`이다. `upgrade`가 `docs/agents/ops.md` 때문에 멈췄으면 `check`를 통과하게 고친 뒤 다시 돌린다. 아래를 보고에 적는다.

- 관리 블록을 고쳐 두어 `upgrade`가 멈췄으면 그 diff. 그 수정을 repo-baseline에 반영할지 소유자에게 묻는다.
- `upgrade`가 그대로 둔 workflow 사본의 이름. workflow가 바뀐 PR은 소유자 병합이다.
- `fix-settings`를 돌렸으면 그 diff.

## 5. 검증

원본 `docs/start.md` 3절의 명령을 모두 실제로 돌리고 출력을 보고에 붙인다. 아래도 더한다.

- `python3 -I .baseline/baseline.py run <setup|check|build>`: 각각 결과 또는 `N/A: <이유>`.
- `git status`: 비밀값 파일이 스테이징되지 않았다.
- GitHub 프로필을 했으면: workflow 파일의 YAML이 파싱된다(쓸 수 있는 도구로). 확인하지 못했으면 그렇게 적는다.

## 6. PR 열기

커밋하고 원본 `docs/start.md` 5절대로 PR을 연다. 아래를 더 지킨다.

- Evidence에는 원본 `docs/start.md` 3절 명령과 함께 이 문서 5절의 출력도 붙이고, 확인하지 않은 범위를 적는다.
- Summary의 완료 기준: 이 저장소에서 `baseline.py run`으로 명령 4칸(`N/A`는 빼고)을 쓸 수 있고 고른 프로필이 동작한다. 깨지면 안 되는 것: 전에 통과하던 프로젝트 명령. `check`·`budget` 통과와 비밀값이 스테이징되지 않은 것은 Evidence에 쓴다.
- 판 올리기(4절)에서 관리 바이트 변경과 POLICY §3의 조건에 맞는 에이전트 사본 삭제만 담았으면 `review-preflight`가 자동 병합으로 볼 수 있다.
- 커밋한 뒤 `code-review`를 돌리고, PR을 연 뒤 결과를 `review-report`로 Review 칸에 쓴다. 소유자 병합이면 새 컨텍스트(하위 에이전트나 새 세션)에서 원본의 `prompts/review.md`로 보안 리뷰를 한 번 더 한다(POLICY §3). 띄울 수 없으면 소유자에게 알린다.

## 완료 보고

```
적용: [새 저장소|옮기기|판 올리기(이전 판 → 새 판)] / GitHub [완료|건너뜀(이유)] / ops [완료|건너뜀(이유)] / team [완료|건너뜀(이유)]
PR: <링크>
명령 4칸: setup=<결과> check=<결과> test=<결과> build=<결과>
migrate 막힘: <없음|푼 것과 남은 것>
doctor: <통과|문제와 고치는 명령>
등급: <자동 병합|소유자 병합(이유)>
소유자가 할 일: <github plan·apply, 큐 토큰(App 변수·Secret), 남은 막힘의 결정, (물을 수 없었으면) 민감한 파일 후보 고르기, (띄울 수 없었으면) 리뷰, 소유자 병합 PR 병합>
제안(반영 안 함): <새 린터 등>
확인하지 않은 것: <목록>
```
