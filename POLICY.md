# 규칙

repo-baseline v2를 쓰는 모든 저장소의 규칙이다. 도구·모델 이름·스택을 고르지 않고 일마다 모델 층만 정한다. 각 저장소의 `AGENTS.md`·`REVIEW.md`가 이 규칙을 맞게 채운다.

옮기는 동안: `.baseline/`이 없는 저장소(v1)는 [v1 판 규칙](https://github.com/minjunkim-labs/repo-baseline/blob/4b556dd2a893efddae2805d3533ee80d5d2862e7/POLICY.md)을 따른다. v1 문서가 가리키는 `POLICY.md`의 절도 그 판의 절이다.

## 1. 트렁크

- 기준 브랜치는 `main` 하나다. 장기 브랜치는 두지 않는다.
- 작업 브랜치는 짧게 산다. 병합은 squash 하나이고, 병합하면 브랜치를 지운다. PR 없이 남은 원격 브랜치는 내용이 `main`에 있는지(squash면 트리 비교) 확인하고 지운다. 없으면 지우지 않고 소유자에게 알린다.
- PR은 작게 만든다. 되돌리기는 revert 한 번이어야 한다.
- 끝나지 않은 기능은 꺼진 피처 플래그 뒤에 두고 `main`에 넣는다. 플래그마다 담당자, 켜는 조건, 지우는 조건을 적는다. 쓰는 곳이 없으면 플래그 체계를 새로 만들지 않는다.
- 플래그가 가르는 동작을 바꾸는 변경이면 Evidence에 플래그를 켠 결과와 끈 결과를 함께 보인다.
- 플래그 뒤에 두지 않은 임시 코드는 지우는 조건을 적은 Issue를 하나 만들고 PR 본문에서 잇는다.

## 2. 완료

- 완료는 주장이 아니라 명령의 실제 출력이다. 명령은 `.baseline/commands.json`의 setup·check·test·build이고 `AGENTS.md`의 명령 칸이 사본이다. 없는 칸은 `N/A: <이유>`다. 사람, 훅, CI가 모두 `python3 -I .baseline/baseline.py run <명령>`으로 부른다.
- 시작 전에 완료 기준을 정해 PR 본문 Summary에 쓴다. Evidence에는 실행한 명령과 결과, 확인하지 않은 범위를 쓴다. 「막힌 곳」은 선택이다. 비어도 실패가 아니고 `enqueue`가 검사하지 않는다.
- 테스트 통과는 실제 실행을 대신하지 않는다. 실행할 수 있는 결과물(앱, 서버, CLI, 스크립트)의 동작을 바꿨으면 그 동작을 사람이 쓰는 길로 직접 돌려 보고, Evidence 「실행 확인」에 돌린 방법과 결과를 쓴다. 안 돌렸거나 돌릴 동작이 없으면 `없음: <이유>`다.
- 반복되는 결정적 작업은 스크립트와 CI가 한다. 에이전트는 판단만 한다.

## 3. 리뷰 등급

| 등급 | 조건 | 리뷰 | 병합 |
| --- | --- | --- | --- |
| 문서 | 바뀐 파일이 모두 정한 경로의 문서(`.md`·`.rst`·`.adoc`)다. 정한 경로는 이름이 `README`·`CHANGELOG`·`CONTRIBUTING`으로 시작하는 파일(어느 깊이든), `changelog.d/` 바로 아래 파일, 맨 위 `docs/` 아래 파일(`docs/agents/` 빼고)뿐이다. 경로는 대소문자를 가리지 않고 출력할 수 있는 ASCII 문자만 받고 구분자는 `/`뿐이며, 점으로 시작하거나 `~`가 들었거나 점·공백으로 끝나는 부분, `\`가 든 경로, 어느 깊이든 `prompts/`·`skills/` 폴더, `docs/agents/` 아래의 README, 지침 파일, 스킬, 관리 파일, 민감한 파일은 늘 뺀다. 사이트 빌드가 `.md`를 코드로 돌리는 저장소(MDX, VitePress)는 그 폴더를 `REVIEW.md` 「민감한 파일」에 쓴다 | 없음. 필수 CI만 | 에이전트가 `enqueue`로 넣는다 |
| 쉬움 | 바뀐 파일이 모두 검토 불필요 목록이다: 정한 경로 밖의 맨 위 폴더 마크업 문서(`GLOSSARY.md` 같은 `.md`·`.rst`·`.adoc`. 더 깊은 것은 빌드가 프롬프트로 넣을 수 있어 뺀다. 지침 파일·스킬·프롬프트·`docs/agents/`는 뺀다)와 바이너리·생성 파일(`baseline.py`의 `ASSET_SUFFIXES`: 이미지·글꼴·소리·영상·pdf와 그 뒤의 Godot `.import`. 씬 설정인 `.glb.import`는 뺀다)뿐이고 민감한 파일이 없다. 경로는 문서 등급과 같게 출력할 수 있는 ASCII 문자만 받고 구분자는 `/`뿐이며, 점으로 시작하거나 `~`가 들었거나 점·공백으로 끝나는 부분이 있거나 `\`가 들었으면 검토 불필요 목록에서 뺀다. 아래 두 예외도 쉬움이다 | 구현 대화를 물려받지 않는 하위 에이전트 한 번 | 에이전트가 `enqueue`로 넣는다 |
| 어려움 | 되돌리기 어려움이거나 민감한 파일·관리 블록을 건드린다. 검토 불필요 목록에 없는 파일(코드, 설정, 데이터, 장면, 스킬, 프롬프트, 지침 파일)을 하나라도 바꾸는 PR도 어려움이다 | 구현 대화를 물려받지 않는 새 세션 하나가 Spec·Standards와 보안 관점을 본다. 다른 모델 패밀리 리뷰는 권장(리뷰 앱, PR마다 남은 첫 앱 하나를 한 번) | 소유자가 diff를 읽고 GitHub 화면에서 큐에 넣는다 |

쉬움이 되는 두 예외:

- upgrade PR: 바뀐 관리 파일·블록·스킬 사본의 sha256이 모두 그 태그의 기록과 같다. settings.json은 고정값·v1 ask 삭제·deny 추가만 본다. ops 프로필의 `docs/agents/ops.md`는 그 태그의 ops 문구에서 옛 파일이 뺀 도구의 줄을 지우고 옛 파일의 `뺀 도구:` 줄을 더한 것과 같아야 한다. 하나라도 다르거나 프로젝트 칸이 바뀌면 일반 규칙이다.
- Dependabot minor·patch 묶음 PR: 작성자와 모든 커밋이 `dependabot[bot]`이고, 바뀐 줄이 manifest·lockfile의 버전·해시뿐이고, 업데이트가 모두 minor·patch다. 다른 사람이 push했거나 major·새 의존성이 있으면 일반 규칙이다.

판정과 진행:

- 등급은 `baseline.py review-preflight`가 바뀐 경로, 관리 블록 해시, 위 예외로 먼저 정한다. 리뷰어는 보고의 「등급」 칸으로 올릴 수만 있다. `enqueue`는 높은 쪽을 쓴다.
- 등급 입력(`AGENTS.md`의 상시 지시 줄, `REVIEW.md`의 「민감한 파일」 절)은 PR 트리가 아니라 base(`main`)에서 읽는다. upgrade 예외의 sha256은 baseline 저장소의 그 태그에서 읽는다. 상시 지시 줄을 만들거나 넓히는 변경과 「민감한 파일」 줄을 지우는 변경은 어려움이다. 시작 파일(`docs/agents/`의 `issue-tracker.md`·`domain.md`·`triage-labels.md`)도 스킬에 지시하므로 거기에 `상시 지시`나 `enqueue`가 든 줄을 새로 쓰는 변경도 어려움이다. 도구는 이 글자만 본다. 그 말이 없어도 큐에 넣으라는 지시를 더했으면 리뷰어가 올린다.
- 리뷰어는 하위 에이전트나 새 세션이다(fork 아님). 구현 에이전트와 다른 작업 폴더(worktree·임시 clone)에서 head를 연다.
- 리뷰를 일회성 headless 실행으로 띄우면 띄운 쪽이 60분 제한을 건다. 제한에 걸리거나 리뷰 보고 없이 끝나면 한 번만 다시 띄운다. 두 번째도 그러면 "병합 준비"라고 보고하지 않고 소유자에게 "리뷰 미완(시간 초과)"를 알린다. 리뷰어가 쓴 Review 칸이 없으면 비워 둔다(`review-status`가 막는다). 리뷰 봇(15분)·리뷰 앱(30분)의 기다림과는 따로다.
- 리뷰어에게는 프롬프트 경로, PR 링크, head가 바뀌었다는 한 줄만 준다. Spec(완료 기준)과 Standards(`REVIEW.md`) 두 축으로 따로 본다.
- 확실한 결함은 리뷰어가 고쳐 커밋한다. 리뷰는 최대 3라운드, 2라운드부터는 바뀐 부분만 본다.
- 어려움 PR만: 3라운드 뒤에도 남은 P1을 고칠지 소유자가 정할 일이면 「남은 지적」에 `- [소유자 판단] P1: <file:line> …`로 남긴다. 리뷰어가 `[Spec|Standards] P1`로 남겼으면 PR을 연 세션이 `review-report <PR> --owner-decision`으로 그 꼬리표만 바꾼다(리뷰한 head와 다른 칸은 리뷰어의 것 그대로다). 이 항목만 남으면 `review-status`가 "병합 준비: 소유자 판단 대기"를 내고 리뷰한 head 뒤 diff를 알려 준다. P0·보안 지적·외부 리뷰 미판정·심각도 없는 항목과 `재리뷰 예외:` 줄이 없는 뒤 커밋은 그대로 막는다. 쉬움 PR에서는 이 꼬리표도 막는다(`enqueue`도 넣지 않는다).
- 다른 모델 패밀리 리뷰(권장, 어려움만): 리뷰 앱은 자동 리뷰를 끄고 설치한다. 우선순위는 고정이다: Claude(anthropic) → Codex(openai) → Gemini(google) → Bugbot(xai). 구현자 패밀리(PR 커밋 trailer에 나온 패밀리 전부)의 앱과 이 PR에서 실패한 앱은 건너뛴다. PR을 연 세션이 PR마다 남은 첫 앱 하나를 지금 head에 `baseline.py cross-review`로만 부르고, 명령은 그 순서가 아닌 앱을 거절하고 소유자 계정의 PR 댓글을 단다. 앞 head에 요청한 앱은 그 head에서 끝났거나 요청한 지 30분 안이면 이 PR의 리뷰로 센다. head가 바뀌었다고 다시 부르지 않는다(봇 리뷰처럼 뒤 커밋은 소유자가 diff로 본다). 실패는 앱의 상태 댓글(Codex, Claude 리뷰 workflow의 `failed`)로 알고, Gemini는 요청 댓글 뒤 30분 안에 Gemini 봇이 단 일일 한도(daily quota limit) 경고 댓글로 안다([PR 401](https://github.com/minjunkim-labs/repo-baseline/pull/401) 댓글, 2026-12-10 확인. 요청보다 먼저 단 경고는 세지 않는다). 앞 head에 요청한 뒤 push가 있어 앱이 뒤 커밋에서 실패했다고 적어도(요청 뒤에 바뀐 상태 댓글) 그 요청의 실패로 본다. 요청한 지 30분이 넘도록 리뷰도 상태 댓글도 없는 앱(진행 중에 멈춘 앱 포함)도 실패로 보고 지금 head에 다음 앱을 부른다. 뒤 순서 앱의 표시가 PR에 있으면 30분 뒤에 온 답은 실패로 둔다(30분 안의 답은 센다. 답한 시각은 앱 리뷰의 제출 시각이나 상태 댓글이 완료로 바뀐 시각이다). 한도 경고를 받은 Gemini는 뒤 순서 앱의 표시가 PR에 있으면 30분 안에 답해도 실패로 둔다. `review-status`는 실패한 앱을 세지 않고, 앞 head에 요청한 앱의 상태(끝남·실패·30분 넘게 답 없음·기다림)를 막지 않는 알림으로 보여 준다. 표시가 가리키는 SHA가 PR 커밋이 아니면(force-push로 빠진 head 포함) 그 표시는 읽지 않는다. Bugbot은 xai로 본다(소유자가 Cursor 설정의 모델을 xai 모델로 둔다. 도구는 못 본다). PR 작성자가 트리거를 다는 gh 계정(소유자)일 때만 쓴다. `review-status`는 PR에 센 앱이 둘 이상이면 막는다(같은 앱을 여러 head에 부른 것은 하나다). 쓸 수 있는 앱을 다 썼을 때(앱마다 없음·실패·건너뜀)만 「외부 리뷰 판정」에 「다른 회사 모델 리뷰 없음: <이유>」를 적고 기다리지 않는다. 지적은 외부 지적처럼 판정한다. 층 바닥은 없고, Bugbot effort는 높음→`default`, 보통→`low`다(최상위 `high`는 안 쓴다).
- 리뷰 봇은 자동 리뷰를 끈다. 어려움 PR은 PR을 연 세션이 리뷰를 맡기기 전에 봇에 한 번 요청한다(`baseline.py bot-review <PR>`가 댓글 `@coderabbitai review`를 단다. 쓰기 권한자의 요청이 이미 있으면 달지 않으니 2라운드부터는 다시 요청하지 않는다). 안 했으면 리뷰어가 한다. 외부 지적은 리뷰어가 판정한 것만 센다.
- 리뷰어는 Review 칸의 「리뷰한 head」「등급」「남은 지적」을 채운다. `enqueue`가 이 세 칸을 읽는다.
- 리뷰 결과는 PR(Review 칸, 스레드 답글)에만 남긴다. 리뷰어는 띄운 세션에 짧은 끝 보고만 하고 다른 세션에는 보내지 않는다. 취약점은 예외다. 「남은 지적」에는 "보안 지적(비공개 전달)"만 적고 내용은 §7의 비공개 경로로 소유자에게 넘긴다(§8).
- 권한 때문에 리뷰어가 push나 댓글을 못 하면 우회하지 않고 고칠 내용을 「남은 지적」에 적는다. 띄운 세션이 고치고 재리뷰는 §5를 따른다.
- 리뷰어가 본문을 고칠 수 없으면 Review 칸을 보고에 남긴다. PR을 연 세션이 그 글을 `git rev-parse --git-path baseline-review.md`가 출력한 파일에 쓰고 `review-report <PR> --file <그 경로> --thread <댓글 id>=<판정>`으로 옮긴다. 이미 같은 판정으로 답한 스레드는 해결만 한다(클라우드는 권한 조회가 막혀 `author_association`이 OWNER·MEMBER·COLLABORATOR인지 본다. 쓰기 권한 없는 구성원 글도 통과하나 `enqueue`는 읽지 않는다). head가 「리뷰한 head」와 다르면 이 명령이 쓰지 않으니 새 head를 다시 리뷰받는다. 그 뒤 커밋이 문서만 바꿨으면(§5) 쓴다.

PR 완료의 정의: PR을 여는 세션은 외부 리뷰 마무리까지가 일이다. 아래를 모두 끝낸 뒤에만 "병합 준비"라고 보고한다.

1. push 10~15분 뒤 `review-status <PR>`로 CI와 봇 리뷰를 본다. 필수 CI는 통과해야 한다. 봇 리뷰는 시작 15분 안에만, 리뷰 앱은 요청 30분 안에만 기다린다. 실패했거나 check가 없거나 건너뛰었으면 기다리지 않는다. 봇은 필수 check가 아니며 `enqueue`도 막지 않는다.
2. 미판정 외부 지적마다 수용·거절·범위 밖 이슈 중 하나로 판정하고 스레드마다 한 번만 답한다. 답과 해결은 `review-report <PR> --file <baseline-review.md 경로> --thread <댓글 id>=<판정>`으로 한다. 경로는 `git rev-parse --git-path baseline-review.md`가 출력한 것이다. `--file`이 없으면 명령이 거절한다.
3. 수정은 판정을 모두 끝낸 뒤 한 번에 push한다. 재리뷰는 최대 3라운드다. `@coderabbitai resolve`로 한꺼번에 닫지 않는다.
4. Review 칸은 `review-report`로만 쓴다.
5. `review-status`가 "병합 준비: 예"를 낼 때만 보고한다(열린 스레드·변경 요청·draft 없음, PR 열림). 문서 등급은 Review 칸이 필요 없다. 쉬움은 「리뷰한 head」가 지금 head와 같거나 그 뒤 커밋이 문서만 바꿨고(§5), 「남은 지적」이 「없음」이거나 P2뿐이다. 어려움은 같거나 뒤 커밋이 §5의 재리뷰 예외이고 Review 칸에 커밋마다 `재리뷰 예외:` 줄이 있어야 한다. 예외가 뒤 커밋을 모두 덮으면 P1도 막지 않는다. P0·보안 지적·외부 리뷰 미판정·심각도가 없는 항목은 늘 막는다. 어려움 PR에서 `[소유자 판단] P1`만 남으면 "병합 준비: 소유자 판단 대기"다. 그때는 "병합 준비"가 아니라 "소유자 판단 대기"와 그 항목을 소유자에게 보고한다. 일회성 headless 리뷰를 두 번 띄워도 보고가 없으면 "리뷰 미완(시간 초과)"로 보고한다.
6. 리뷰어가 봇 리뷰를 못 기다려 「남은 지적」에 "외부 리뷰 미판정"을 적고 끝냈으면 PR을 연 세션이 1~5번을 이어서 한다. 리뷰어는 끝내기 전에 `review-status`로 열린 스레드를 모두 판정했는지 본다.

모델 층(ADR 0002, 용어는 `GLOSSARY.md`):

| 일 | 모델 층 | effort |
| --- | --- | --- |
| 기계적 작업 | 스크립트가 한다. 남는 판단만 가벼움 | 낮음 |
| 읽기 전용 조사 | 가벼움 | 보통 |
| 설계 | 무거움 | 높음 |
| 구현 | 보통. 되돌리기 어려운 일로 보이면 무거움 | 보통 / 높음 |
| 문서 리뷰 | 없음(필수 CI만) | - |
| 쉬움 리뷰 | 보통, 단 구현자의 층 이상 | 보통 |
| 어려움 리뷰 | 무거움(고정) | 높음 |

- 바닥: 어려움 리뷰는 무거움·높음이다. 리뷰어의 층은 구현자의 층 이상이고 층은 올릴 수만 있다. `review-preflight`가 리뷰 층을 출력한다.
- 사람이 연 세션은 조율한다. 설계·구현·수정·리뷰는 이 표의 층으로 띄워 맡기고 직접은 판정·보고·기계적 작업만 한다. 띄울 수 없으면 설계·구현·수정만 직접 하고 리뷰는 사람에게 알린다.
- 띄우는 에이전트는 사용자 전역 지시의 층 표에서 모델과 effort를 찾아 둘 다 명시한다. 칸이 없는 층이나 effort 단계는 한 단계 위를 쓴다.
- 커밋 trailer는 띄운 에이전트가 자기 모델 이름으로 쓴다.
- 층 표가 없거나 모델을 못 바꾸면 부른 세션의 모델을 물려받고 보고에 적는다. 바닥보다 낮으면 리뷰하지 않고 사람에게 알린다.
- 리뷰어는 실제 돈 모델을 Review 칸 「리뷰한 모델」에 적는다(도구가 바꿀 수 있다).

## 4. 되돌리기와 민감한 파일

되돌리기 쉬움·어려움은 "망가지면 누가 무엇을 잃나"로 정한다. 작성자가 아니라 diff로 정하고, 애매하면 어려움이다.

- 되돌리기 어려움: 돈, 계정 접근, 다른 사람 데이터의 노출. 데이터 삭제나 복구가 어려운 migration. 비밀값·인증·권한을 넓히는 변경. 새 workflow 쓰기 권한. 대량 발송. 영향 범위가 넓거나 복구가 불확실함. 아래 민감한 파일.
- 되돌리기 쉬움: 위에 해당 없음. 단 쉬움 등급은 이것만으로 정하지 않는다(§3 표: 파일이 검토 불필요 목록에 있어야 한다).

민감한 파일(권한·돈·자동화·리뷰를 바꾸는 파일):

| 경로 | 무엇 |
| --- | --- |
| `.github/workflows/**` | CI workflow |
| 저장소·CI 설정 | 예: `.github/dependabot.yml`, `CODEOWNERS` |
| 의존성 manifest·lockfile | 위 Dependabot 예외에서만 민감한 파일로 보지 않는다 |
| 에이전트 설정 폴더와 `.mcp.json` | `.claude/`·`.agents/`·`.codex/`·`.cursor/` 같은 폴더(하위 폴더 포함)와 `.mcp.json` |
| `.baseline/` 전체 | 등급, 큐 넣기, 검사를 정한다 |
| `.mise.toml` | 툴체인 판 |
| `.gitattributes`(하위 폴더 포함) | 줄 끝과 diff 표시 방식을 정한다 |
| 저장소가 정한 경로 | 인증, 결제, 권한, migration, 저장 형식 등. `REVIEW.md`의 「민감한 파일」 절에 적는다 |

PR 본문 Merge Danger에 영향 범위, 되돌리는 법, 걸린 민감한 파일을 적는다.

## 5. 병합

- 상시 지시: 코어 `AGENTS.md`의 한 줄이다. 문서·쉬움 PR은 에이전트가 `python3 -I .baseline/baseline.py enqueue <PR> <리뷰한 head>`로 머지 큐에 넣는다. 소유자가 끄려면 이 줄을 지운다.
- `enqueue`는 넣기 직전에 등급, PR이 fork가 아니고 작성자와 모든 커밋 작성자(GitHub이 커밋 이메일로 이은 계정)가 쓰기 권한이 있는 계정(Dependabot 예외는 `dependabot[bot]`)인지(클라우드 세션의 커밋 이메일 `noreply@anthropic.com`은 커밋 작성자 검사만 건너뛴다. fork가 아니라 그 브랜치에 push한 사람도 쓰기 권한자다. 이메일은 위조할 수 있어 push한 사람을 증명하지 않는다), head가 그 SHA인지, 필수 CI 통과, 해결하지 않은 리뷰 스레드가 없음, 사람이 남긴 변경 요청이 없음, 본문 「완료 기준」·「실행 확인」 칸이 비지 않음(upgrade·Dependabot 제외), (쉬움이면) 리뷰 보고의 「리뷰한 head」(그 SHA이거나 그 뒤 커밋이 문서만 바꿈)·「등급」·「남은 지적」(없음이거나 P2뿐)과 보고 뒤에 판정하지 않은 외부 리뷰가 없음을 계산하고 `expectedHeadOid`로 넣는다. 하나라도 맞지 않으면 넣지 않고 이유를 출력한다. 어려움 등급은 늘 거부하고, 건너뛰는 옵션은 없다.
- 코어 `.claude/settings.json`은 되돌릴 수 없는 일(비밀값 읽기·올리기, `main`·강제 push, `git reset --hard`·`git clean`, 저장소 설정 쓰기, `enqueue` 밖의 병합)을 deny로 막고 ask는 두지 않는다. `enqueue`의 allow 규칙은 두지 않는다. `PreToolUse` 훅(`.claude/hooks/allow_enqueue.py`)이 `enqueue <번호> <40자 SHA>` 꼴이고 사본의 sha256이 `settings.json`에 고정한 값과 같을 때만 허용한다. 같은 훅이 같은 고정값으로 읽기·PR 댓글 명령(`review-preflight`, `review-status`, `review-report`, `cross-review`, `bot-review`, `check`, `budget`)도 허용한다. `review-report`만 `--owner-decision`을 받는다. `unlabel <번호> <라벨>`도 허용한다. 옵션은 받지 않고, 라벨은 `github apply`가 만드는 라벨(`baseline.py`의 `LABELS`)이어야 한다. 다른 라벨은 프로젝트가 작업을 막는 데 쓸 수 있어 묻는다. `ready-for-human`·`wontfix`는 에이전트를 멈추는 라벨이라 떼려면 늘 묻는다. `run`·`doctor`는 고정하지 않은 `.baseline/commands.json`·`.mise.toml`이 정한 명령을 돌리므로 허용하지 않는다. 셸 기호(`;`·`|`·`<`·`$` 등)나 모르는 옵션이 있거나, PR이 번호가 아니거나(URL은 다른 저장소에 쓸 수 있다), `--remote`가 `origin`이 아니거나, `review-report --file`이 `git rev-parse --git-path baseline-review.md`가 가리키는 파일이 아니면 허용하지 않는다. 그 파일은 git 폴더 안이라 커밋되지 않고, linked worktree마다 따로 있다. 훅은 두 경로를 실제 경로로 바꿔 비교하고, 그 자리가 symlink나 하드 링크면 허용하지 않는다. Bash 도구는 stdin을 주지 않으므로 `--file -`은 허용하지 않는다(사람은 쓸 수 있다). 리뷰어가 쓰는 `python3 -I <(git --no-replace-objects show --no-textconv origin/main:.baseline/baseline.py) …`도 `enqueue` 밖의 같은 명령을 허용한다. 에이전트가 ref를 옮길 수 있으므로 훅이 같은 git 명령을 돌려 그 바이트의 sha256이 고정값과 같을 때만 허용한다. 훅은 그 경로가 blob일 때만(`cat-file -t`) 그 명령을 돌리고, 두 옵션은 출력을 저장된 blob 그대로 둔다. 훅과 명령 사이에 동시에 도는 다른 프로세스가 ref나 사본을 바꾸는 경우는 로컬 사본과 같이 막지 않는다. `review-report`는 읽을 때 그 파일을 symlink를 따르지 않고 열어 일반 파일이고 링크가 하나인지 다시 본다. 훅의 git(`rev-parse`, `cat-file`, blob의 `show`)은 저장소 설정이 정할 수 있는 프로그램 가운데 알려진 것(fsmonitor, 훅, pager, partial clone이 빠진 객체를 받는 fetch 등)을 끄고 부른다. 모든 설정을 막는 샌드박스는 아니다. 훅의 환경에 `GIT_EDITOR`·`GIT_PAGER`·작성자 정보 같은 몇 개 밖의 `GIT_*` 변수가 있으면 허용한 명령의 git이 다른 저장소나 객체를 읽을 수 있으므로 허용하지 않는다(셸 profile이 더하는 변수는 훅이 보지 못한다). 4 MiB가 넘는 사본은 해시하지 않는다. git이 실패하면 허용하지 않고 평소처럼 묻는다. 훅은 명령 확인만 없앤다. Claude Code에서 `.git`은 보호 경로라 그 파일을 쓸 때 default·acceptEdits 모드는 묻고 auto 모드는 분류기가 정한다([문서](https://code.claude.com/docs/en/permission-modes#protected-paths), 2026-12-06 확인). linked worktree에서는 그 파일이 작업 폴더 밖에도 있다. `enqueue`는 GraphQL을 써서 로컬에서는 직접 부르고, 클라우드(프록시가 GraphQL을 막는다)에서는 `github/enqueue.yml` workflow에 `/enqueue <리뷰한 head>` 댓글로 요청한다. workflow는 같은 검사를 GitHub 쪽에서 돌려 큐에 넣고 PR에 댓글로 답한다. `issue_comment` 실행은 늘 기본 브랜치의 workflow 파일과 `.baseline/` 사본으로 돌아 PR이 그 코드를 바꾸지 못한다. 요청한 사람이 쓰기 권한자여야 한다. 이 workflow를 더하거나 바꾸는 PR은 어려움이다(`REVIEW.md` 민감한 파일).
- 에이전트가 머지 큐에 넣는 길은 `enqueue` 하나다. 어려움 PR(§3)과 fork PR(`enqueue`가 거부한다)은 소유자가 GitHub 화면에서 넣는다. `gh pr merge`, 큐를 우회하는 병합, 자동 병합은 쓰지 않는다(저장소 설정 `allow_auto_merge: false`).
- 큐는 최신 `main` 위에서 필수 CI를 다시 돌리고 squash로 병합한다. PR에 base를 합치지 않고 최신 브랜치 요구(`strict`)는 끈다.
- head가 바뀌면 다시 리뷰한다. 쉬움 PR은 리뷰한 head 뒤 커밋이 문서만 바꿨으면 다시 리뷰하지 않는다. 그 커밋들이 바꾼 파일(이름을 바꾼 파일은 옛 이름도)이 모두 문서 등급(§3 표의 정한 경로, `review-preflight`와 같은 규칙, 입력은 base)이어야 한다. 아무도 diff를 읽지 않으므로 기계로 확인할 수 있는 이 경우만 허용한다. `enqueue`·`review-status`·`review-report`·클라우드 `/enqueue`가 compare의 파일 목록과 커밋마다의 파일 목록으로 계산하고(merge 커밋이 있으면 다시 리뷰한다) `재리뷰 예외:` 줄은 쓰지 않는다. 리뷰한 head가 지금 head의 조상이 아니거나 커밋 목록을 다 읽지 못하는 등 의심스러우면 다시 리뷰한다. 이때 `enqueue`에는 지금 head를 준다(`expectedHeadOid`가 확인한 그 head에 묶인다). 어려움 PR은 리뷰 뒤 바뀐 부분이 문서뿐이거나 리뷰 보고의 지적을 그대로 고친 것이면 다시 리뷰하지 않는다. 그 지적이 P1이어도 `review-status`가 막지 않고 소유자가 병합 전에 diff로 본다. 그 커밋과 까닭은 `review-report --exception`으로 Review 칸에 적는다. 바뀐 부분이 새 동작을 더하면 다시 리뷰한다.
- GitHub 저장소는 조직 소유 공개 저장소로 두고 PR 필수, 필수 CI, 머지 큐, force push·삭제 금지를 켠다. 머지 큐는 그때만 쓸 수 있다([문서](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/configuring-pull-request-merges/managing-a-merge-queue), 2026-11-16 확인).
- 클라우드 에이전트에게 주는 비밀값에는 병합 권한이 없다.

남는 틈:

- `enqueue`는 리뷰 보고의 글을 읽을 뿐이다. 다른 컨텍스트가 실제로 리뷰했는지는 기계로 증명하지 못한다. 문서·쉬움 등급에서만 생기고, 필수 CI·머지 큐·revert가 뒤를 받친다.
- 클라우드의 `/enqueue` 댓글은 쓰기 권한자의 계정으로 달린다. 에이전트가 그 계정으로 직접 달아도 workflow가 같은 검사를 하므로 `enqueue` 명령과 다르지 않다. 큐 호출만 GitHub App 토큰으로 한다. `GITHUB_TOKEN`으로 넣으면 `merge_group` CI가 돌지 않는다(`github/README.md` 「큐 토큰」).
- "어려움 PR은 사람이 병합"은 서버가 막지 않는다. 에이전트가 소유자 계정의 `gh` 토큰을 쓰기 때문이다. 로컬 deny와 `enqueue`의 거부가 막지만 우회할 수 있고, 일부러 한 우회는 규칙 위반이다. 훅의 고정값도 Bash가 `.claude/`에 쓰는 명령(`git checkout -- .claude`, `cp`)으로는 바뀔 수 있다. 서버에서 막아야 하면 에이전트용 봇 계정과 `CODEOWNERS` 필수 리뷰를 쓴다.
- Projects 스레드는 저장소 deny·훅을 적용하지 않는다. 대책은 [WORKFLOW.md](WORKFLOW.md) 「Projects 스레드의 deny」.

## 6. 회고

- 같은 리뷰 지적이 두 번 나오면 환경으로 옮긴다. 회고는 필요할 때 [prompts/retro.md](prompts/retro.md)로 한다.
- 장치는 사고가 난 뒤에 더한다. 되돌림(revert·핫픽스)이 생기면 그 층에만 검사를 더한다. 지표는 되돌림 수 하나다.
- 서로 어긋나거나 쓸모없어진 규칙을 지우는 제안도 한다. 사용자가 고른 제안만 반영한다.
- 규칙의 원본은 저장소 파일이다. 도구의 지침(예: 프로젝트 지침, 전역 규칙)에는 저장소를 가리키는 말만 둔다. 도구가 메모리(예: 자동 메모리)에 쌓은 교정은 규칙이 아니라 회고의 입력이고, 사용자가 고른 것만 저장소로 옮긴다.

## 7. 비밀값

- 비밀값(`.env*`, 키, 토큰, 인증서)은 읽거나 커밋하지 않는다. 에이전트 설정의 거부 규칙에 넣는다. GitHub에서는 push protection이 2차 방어다.
- 장기 키는 소유자 기기에만 둔다.
- 비밀값이 커밋되면 먼저 키를 폐기하고 새로 발급한다.
- 취약점 제보는 비공개 경로(예: GitHub 비공개 취약점 보고)로 받는다.

## 8. 작업 추적

- 시작 전에 열린 PR과 Issue에서 같은 일을 찾는다. 있으면 그 PR을 잇거나 소유자에게 묻는다.
- 작업의 원본은 GitHub Issue 한 곳이다. Issue를 대신하거나 Issue와 동기화하는 GitHub 밖 작업 추적 도구(예: Linear, Jira)는 쓰지 않는다. 우선순위·일정은 Restricted Issue 필드에 둔다(WORKFLOW 「계획 관리」).
- 우선순위·일정·내부 판단과 취약점 설명은 공개 Issue·PR·커밋에 적지 않는다. 공개 Issue에는 Restricted Issue 필드 값이 들지 않는다([GLOSSARY 「공개 Issue」](https://github.com/minjunkim-labs/repo-baseline/blob/main/GLOSSARY.md)).
- PR 본문에 원본 Issue를 닫는 키워드와 함께 적는다. 예: `Closes #12`.
- 작업 중 그 PR의 완료 기준 밖에서 결함을 찾으면 그 PR에서 고치지 않고 재현 방법을 적은 Issue를 하나 남긴다. 취약점은 공개 Issue에 쓰지 않고 §7의 비공개 경로로만 알린다.

## 9. 바닥

완화하지 않는 것이다. 다른 규칙과 부딪히면 이 절이 먼저다.

- `main` 보호: PR 필수, 필수 CI, 머지 큐, force push·삭제 금지. 서버가 막는다.
- 비밀값을 읽거나 커밋하지 않는다(§7).
- 돈, 인증·권한, 복구가 어려운 데이터 migration, workflow 쓰기 권한, 에이전트 설정 폴더, `.baseline/`를 건드리는 PR은 사람이 diff를 읽고 병합한다. 예외는 §3 upgrade 예외뿐이다. 사람이 baseline에서 한 번 판단한 규칙을 그대로 적용하는 일이라서다.
- 우선순위·일정·내부 판단과 취약점 설명을 공개 Issue·PR·커밋에 적지 않는다.
- 브랜치 보호·저장소 설정·CI workflow를 사람 승인 없이 바꾸지 않는다.
