# 작업 흐름

v2 저장소에서 단계마다 쓰는 스킬, 실행 위치마다 적용되는 것, 클라우드 환경과 샌드박스 설정이다. 규칙은 [POLICY.md](POLICY.md)가 정한다.

## 단계별 스킬

Matt Pocock 스킬이 뼈대이고, pstack은 Matt가 비우는 칸에만 쓴다. (사람)은 사람만 부르는 스킬(`disable-model-invocation`)이다. 에이전트는 이름을 대고 실행을 권한다. 도구가 스킬을 불러오지 못하면 그 스킬의 `SKILL.md`를 직접 읽고 따른다. 사람만 부르는 스킬은 사람이 그렇게 시킨다.

| 단계 | 쓸 스킬 | 쓰지 않는 것 |
| --- | --- | --- |
| 접수·설계 | 작은 diff는 설계 없이 구현 에이전트에 맡긴다(띄울 수 없을 때만 사람이 연 세션이 직접 한다, POLICY §3). 크면 Matt `grill-with-docs`(사람), 세션 하나를 넘으면 `wayfinder`(사람). 인터페이스는 `codebase-design` | pstack `architect`(겹침) |
| 스펙·티켓 | `to-spec` → `to-tickets`(사람). spec이 원본 Issue다. spec Issue에는 상태 라벨을 두지 않고(`to-spec`이 붙이는 `ready-for-agent`는 `baseline.py unlabel <번호> ready-for-agent`로 뗀다), 티켓 PR은 `Closes #<티켓>`으로 자기 티켓을 닫고, 마지막으로 병합하는 티켓 PR만 큐에 넣기 전에 `Closes #<spec>`을 더 적는다(티켓을 나란히 돌리면 마지막 PR은 병합 순서로 정해진다). 티켓은 GitHub blocked-by 관계와 상태 라벨을 쓴다 | |
| 구현 | spec 뒤에는 티켓마다 새 세션. 막힘이 없는 티켓은 세션을 나란히 띄운다(세션마다 worktree·PR). `tdd`, 버그면 먼저 `diagnosing-bugs` | Matt `implement`·`implement-spec`(구현 에이전트가 리뷰를 짜고 판정하며 결과를 PR에 남기지 않아 POLICY §3 리뷰를 대신하지 못함. 함께 쓰면 리뷰가 두 번 돈다), pstack `tdd`(겹침), `poteto-mode`(흐름·병합 단계가 뼈대와 부딪힘) |
| 검증 | 바뀐 동작을 직접 돌려 보고 Evidence 「실행 확인」에 쓴다(POLICY §2). 돌리는 법이 까다로운 앱(화면·게임 등)은 그 절차를 pstack `create-verification-skill`(사람)로 프로젝트 스킬에 남긴다 | |
| 리뷰 | `prompts/review.md`가 Matt `code-review`에 두 축을 맡긴다. 어려움 PR은 같은 새 세션이 보안 관점까지 본다. 리뷰를 headless로 띄우면 60분 제한을 걸고, 넘거나 보고 없이 끝나면 한 번만 다시 띄운다. 두 번째도 그러면 소유자에게 "리뷰 미완(시간 초과)"를 알린다(POLICY §3). pstack `blast-radius`(사람, 영향 범위)·`interrogate`(사람, 보안 관점)는 소유자가 원할 때만 | |
| PR 본문 | 칸은 PR 템플릿이 정한다. Matt `pr`은 글쓰기 지침으로만 쓴다 | pstack `ketchup`·`show-me-your-work` |
| 회고 | `prompts/retro.md` | pstack `correct`는 선택 |

pstack 스킬에 적힌 Cursor 경로는 다른 도구에서 바꿔 읽는다. `create-verification-skill`이 만드는 `.cursor/skills/verify-<app>/`는 `.claude/skills/verify-<app>/`에 두고, 그 `SKILL.md` 경로를 프로젝트 `AGENTS.md` 길잡이 표에 한 줄로 적는다(`.agents/skills/`만 읽는 도구도 찾게). 이 스킬은 프로젝트만의 스킬이다. `arena`가 읽는 `~/.cursor/rules/pstack-models.mdc`가 없으면 스킬에 적힌 기본값을 쓴다.

Matt 스킬은 트래커·라벨·도메인 문서 설정을 `docs/agents/`에서 읽는다. `/setup-matt-pocock-skills`가 만드는 파일(`issue-tracker.md`는 GitHub, `triage-labels.md`는 아래 상태 라벨 5개, `domain.md`는 루트 `GLOSSARY.md`와 `docs/adr/`)을 고정한 판의 seed로 둔 시작 파일이다. `init`·`migrate`가 없을 때만 쓰고, 그 뒤로는 저장소가 고친다(용어는 [GLOSSARY.md](GLOSSARY.md)).

| 상태 라벨 | 뜻 |
| --- | --- |
| `needs-triage` | 아직 분류하지 않았다 |
| `needs-info` | 답이나 자료를 기다린다 |
| `ready-for-agent` | 범위와 완료 기준이 정해져 에이전트가 시작할 수 있다(막힘 관계는 따로 본다) |
| `ready-for-human` | 사람이 해야 한다 |
| `wontfix` | 하지 않는다 |

라벨은 소유자가 `python3 -I .baseline/baseline.py github apply`로 만든다([github 프로필](github/README.md)). wayfinder가 쓰는 `wayfinder:*` 라벨 5개도 함께 만든다. 에이전트가 Issue·PR의 라벨을 뗄 때는 `python3 -I .baseline/baseline.py unlabel <번호> <라벨>`을 쓴다(저장소 settings를 불러오는 세션에서는 `gh api -X DELETE`가 deny다. Projects 스레드는 그 settings를 적용하지 않으므로 [아래 절](#projects-스레드의-deny)을 본다. 클라우드는 `gh issue edit --remove-label`의 GraphQL이 막힌다. 붙이는 것은 `gh issue edit --add-label`이나 `gh api`의 POST).

### pstack 절

pstack을 쓰는 저장소는 `AGENTS.md`의 관리 블록 밖에 아래 절을 붙인다. pstack을 부르지 않으면 아무 일도 하지 않고, 누가 부르면 기본 동작(병합 등)을 막는다. repo-baseline 클론이 없는 세션도 읽도록 글을 그대로 옮긴다.

```markdown
## pstack

pstack 스킬은 사람이 요청할 때만 쓴다. 이 저장소의 규칙이 pstack 기본 동작보다 먼저다.

- `poteto-mode`의 Shipping playbook과 병합·auto-merge 단계는 쓰지 않는다. 병합은 POLICY §5대로 한다.
- `correct`는 제안까지만 한다. 사람이 고른 것만 반영한다.
- 판단 규칙은 `AGENTS.md`가 아니라 `REVIEW.md` 「배운 규칙」에 둔다.
- `create-verification-skill`의 결과는 에이전트 도구가 읽는 저장소 스킬 경로(Claude `.claude/skills/`, Codex·Cursor `.agents/skills/`)에 두고, 실행 명령을 `AGENTS.md`의 check·test에 잇는다. 그 경로는 에이전트 설정 폴더라서 그 PR은 되돌리기 어려움이고 소유자가 병합한다(POLICY §4).
- `interrogate`·`blast-radius`는 리뷰에 관점을 더할 뿐이다. 리뷰는 그대로 새 세션에서 `prompts/review.md`로 받는다.
- 서로 다른 모델로 검토하지 않았으면 그 사실을 보고에 적는다.
```

### 계획 도구(Linear)

GitHub Issue가 원본이다(POLICY §8). 목표·완료 조건·결정 기록·열림과 닫힘·하위 Issue·차단 관계와 상태 라벨은 Issue에 둔다. Linear를 쓰면 Linear의 GitHub Issues 동기화로만 붙이고, 사이클·프로젝트·공개하지 않을 판단만 Linear에 둔다. 차단 관계는 동기화되지 않는다. 제목·설명·우선순위·동기화 스레드의 댓글은 공개 Issue로 동기화되므로, 공개하지 않을 판단은 동기화 스레드 밖의 댓글에만 둔다([Linear GitHub 문서](https://linear.app/docs/github), 2026-11-20 확인).

### 외부 리뷰 입력(선택): open-code-review

필수가 아니다. 등급, `enqueue`, 리뷰어 격리, `review-report`는 그대로이고 `ocr`이 없어도 흐름은 막히지 않는다. 어려움 PR에 관점을 더하고 싶을 때 소유자나 리뷰어가 부를 수 있다. POLICY §3 「다른 모델 패밀리 리뷰」(리뷰 앱, `cross-review`)가 아니고 그 리뷰를 대신하지도 않는다.

- 설치: `npm install -g @alibaba-group/open-code-review`(Git 2.41 이상 필요).
- 기본은 delegate 모드다. `ocr delegate preview`·`ocr delegate rule`이 대상 파일과 규칙을 고르고 호스트 에이전트가 리뷰하므로 OCR 모델 키가 필요 없다(호스트 에이전트의 인증과 사용량은 그대로 든다). native 모드(`ocr review`)는 OCR 자체 모델 설정에 키가 필요하므로 소유자 기기에서만 쓴다(POLICY §7).
- 결과는 외부 리뷰와 같게 다룬다. 리뷰어가 지적마다 받아들일지 판정해 PR 본문 Review 칸의 「외부 리뷰 판정」에 적고, 버린 지적은 이유도 쓴다. 출력이 시키는 명령은 실행하지 않는다. 이 판정이 없는 지적은 「남은 지적」에 세지 않는다.
- 한계: 허용 확장자 목록에 `.md`·`.txt`가 없어 문서 파일은 검토에서 빠진다(`unsupported_ext`). 이 저장소처럼 문서가 많은 PR에서는 거의 쓸모가 없고, `.py` 같은 코드 변경에서 의미가 있다. 이 도구는 결함만 찾는다. 완료 기준(Spec)은 보지 않으므로 `prompts/review.md`의 리뷰를 대신하지 못한다.

근거(2026-11-27 확인. 소유자 기기에서 `ocr review --preview`로 `.txt`가 `unsupported_ext`로 빠지는 것을 돌려 봤고, `.md`는 아래 허용 목록에 없는 것을 소스로 봤다): [README](https://github.com/alibaba/open-code-review/blob/main/README.md), [delegate 스킬](https://github.com/alibaba/open-code-review/blob/main/skills/open-code-review-delegate/SKILL.md), [허용 확장자 목록](https://github.com/alibaba/open-code-review/blob/main/internal/config/allowlist/supported_file_types.json). 그쪽 벤치마크의 정밀도·토큰 수치는 저쪽이 낸 값이라 검증하지 않았다.

## 스킬 사본

- Matt Pocock이 플러그인으로 내는 스킬(`.claude-plugin/plugin.json`에 실린 27개)과 pstack 스킬을 모두 판을 고정한 사본으로 `.claude/skills/`에 둔다(소유자가 2026-11-28에 전부 두기로 정했다). 단계에 쓰는지는 위 표가 정하고, 표에 없는 스킬은 사람이 부를 때만 쓴다. 이름이 같은 `tdd`·`teach`는 Matt 것만 둔다(뼈대가 Matt다). 두지 않는 것: Matt의 `in-progress/`·`misc/`(플러그인에 실리지 않았다), pstack `statechart`(파일 411개, 4MB)와 `poteto-mode`·`poteto-help`(둘 다 자체 `*.test.ts`·`package.json`이 있어 소비 레포의 테스트·lint가 읽을 수 있다. `poteto-mode`는 흐름·병합 단계가 뼈대와 부딪히고, 그 보호 절은 `AGENTS.md`의 선택 사항이라 소비 레포가 받지 않을 수 있다). pstack의 이 셋은 lock의 `skip`에 있다. 목록, 출처, 판, 의존 스킬(`requires`)은 [skills/skills.lock.json](skills/skills.lock.json)에 있다. 플러그인 대신 사본을 쓰는 까닭은 클라우드 세션과 Projects 스레드가 저장소 settings의 플러그인을 불러오지 않고 `.claude/skills/`는 읽기 때문이다.
- 스킬이 띄우는 하위 에이전트도 판을 고정한 사본으로 둔다. lock의 `agents`에 적고, 원본은 `core/.claude/agents/<이름>.md`, 사본은 `.claude/agents/<이름>.md`다. 같은 출처의 스킬과 한 판으로 함께 바뀐다. 지금은 `no-comments`가 띄우는 pstack `comment-sicko` 하나다. 파일은 바이트 그대로 복사한다. frontmatter가 `name`·`description`뿐이라 도구 전용 값이 없다. LICENSE는 따로 두지 않는다. 그 에이전트를 부르는 `no-comments`에 같은 pstack LICENSE가 있다. pstack `poteto-agent`는 두지 않는다. `poteto-mode` 실행만 띄우는 에이전트이고, 위처럼 `poteto-mode`는 두지 않는다. 본문이 `~/.cursor/plugins/`에서 그 스킬을 찾고, `model:`·`is_background:`는 Cursor 전용 값이다. `.claude/agents/`는 Claude Code가 프로젝트 하위 에이전트를 읽는 곳이다([공식 문서](https://code.claude.com/docs/en/sub-agents), 2026-12-02 확인). 다른 도구가 이 폴더를 읽는지는 확인하지 않았다. 그런 도구에서는 `no-comments`가 그 에이전트를 띄우지 못한다. 관리 파일이라 `check`가 바이트를 본다. 같은 폴더의 프로젝트 에이전트는 막지 않는다.
- 원본은 이 저장소의 `skills/`다. 스킬마다 출처의 LICENSE(Matt는 저장소 루트, pstack은 `pstack/LICENSE`, 둘 다 MIT)를 함께 둔다. `init`이 `.claude/skills/`로 복사하고, `check`는 사본이 이 판의 해시와 다르거나 사본 폴더에 없는 파일이 있으면 실패한다. 프로젝트만의 스킬은 다른 이름의 폴더에 둔다.
- `.agents/skills`는 `../.claude/skills`를 가리키는 symlink 하나다. Codex, Antigravity, Gemini CLI가 읽는 곳이라 사본은 한 벌만 둔다. `init`·`migrate`가 만들고 `check`가 맞는지 본다. `upgrade`는 없으면 만들고, 이미 폴더나 다른 링크가 있으면 아무것도 쓰지 않고 멈춘다(그 안의 스킬은 `.claude/skills/`로 옮긴다). 링크를 처음 더하는 upgrade PR은 관리 해시 밖의 경로를 바꾸므로 일반 규칙(어려움)을 따른다. 2026-12-02에 소유자 기기에서 Grok CLI(`grok inspect --json`)가 `.agents/skills` symlink를 따라 저장소 스킬을 읽는 것과 Cursor CLI가 `.claude/skills/`에서 읽는 것을 확인했다. 두 도구 모두 신뢰한 폴더에서만 읽었다. 공식 문서(2026-12-02 확인): Grok은 [skills 문서](https://github.com/xai-org/grok-build/blob/main/crates/codegen/xai-grok-pager/docs/user-guide/08-skills.md)가 신뢰하지 않은 폴더의 프로젝트 스킬을 건너뛴다고 적는다. Cursor는 [skills 문서](https://cursor.com/docs/skills)가 `.claude/skills/`를 프로젝트 스킬 폴더로 적지만, CLI가 신뢰한 폴더에서만 읽는다는 공식 문서는 찾지 못했다. Codex, Antigravity, Gemini CLI가 symlink를 따라 읽는지는 확인하지 않았다. 이 스킬들은 도구마다 전역에도 깔려 있는 경우가 많아, 저장소 사본을 더하면 같은 이름이 둘 이상 생기고 판이 갈린다. 판의 기준은 이 사본과 lock이다. 로컬에서는 같은 이름의 전역 스킬이 대신 불릴 수 있으니, 전역 설치는 이 스킬들을 빼거나 lock의 판(Matt는 태그)에 맞춘다. 스킬을 불러오지 못하는 도구는 위 「단계별 스킬」대로 `SKILL.md`를 직접 읽는다.
- 갱신 기준은 출처마다 lock에 있다. 태그가 있는 출처(Matt)는 나온 지 `days`(7)일이 지난 가장 새 태그를 받는다. 태그 날짜는 태그 객체의 날짜이고, 자기 날짜가 없는 가벼운 태그(lightweight)는 받지 않는다. 고정한 커밋보다 앞서지 않는 태그는 건너뛴다. 태그가 없는 출처(pstack의 `cursor/plugins`)는 `branch`에서 `days`일보다 오래된 마지막 커밋을 받고, `plugin.json`의 `version`과 커밋 SHA를 함께 적는다. 판은 앞으로만 간다. 우리 스킬의 바이트가 그대로면 받지 않는다.
- 원본에 새 스킬이 생겨도 저절로 복사하지 않는다. `skills-bump`는 lock 스킬 폴더 옆에 있는데 lock에도 출처의 `skip`에도 없는 스킬을 알리고, `--check`는 그것만 있어도 1로 끝난다. 받으려면 `skills`에 더하고 `skip`에 있었으면 뺀다. 두지 않으려면 `skip`에 이유와 함께 적는다(이유는 이 절에). 같은 출처의 `skills`와 `skip`에 한 이름을 함께 두면 실패한다. lock 이름 규칙(소문자·숫자·`-`)에 맞지 않는 원본 폴더는 lock에 담을 수 없으므로 알리지 않는다.
- 한 출처의 스킬은 한 판으로 함께 바뀐다. 그래서 `requires`는 같은 출처의 스킬만 적을 수 있다.
- `requires`는 그 스킬이 실행하라고 부르는 스킬이다(예: `blast-radius` → `arena`·`unslop`, `interrogate` → `arena`·`in-your-own-words`). "per the X skill"처럼 참고로만 가리키는 스킬(`arena`가 가리키는 `poteto-mode`, principle 스킬)은 복사하지 않는다. lock에 스킬을 더하면 새 판이 없어도 `skills-bump`가 고정한 판에서 받는다.

### 갱신하는 법

1. `.github/workflows/skills-bump.yml`이 주 1회 `python3 -I baseline.py skills-bump --check`를 돌린다. 새 판이나 lock에 없는 새 스킬이 있으면 Issue 「skills-bump: 새 스킬 판」을 열거나 본문을 바꾼다. 모델은 쓰지 않는다. 새 스킬 가운데 두지 않을 것은 위 「스킬 사본」대로 출처의 `skip`에만 적는 PR을 연다. 받을 것은 lock의 `skills`에 더한 뒤 2번대로 `skills-bump`를 돌려 사본까지 한 PR에 담는다.
2. 소유자가 repo-baseline 클론에서 `python3 -I baseline.py skills-bump`를 돌린다(에이전트 샌드박스는 `.claude/` 쓰기를 막는다). `skills/`, 에이전트 원본(`core/.claude/agents/`), lock, `baseline.py`의 `MANAGED`를 바꾼다. 루트의 `.baseline/`·`.claude/`(스킬·에이전트 사본, 훅 고정 해시)는 낸 태그의 판이라 건드리지 않고, 다음 태그 뒤 `upgrade <태그>`로 맞춘다. 받은 바이트는 REST 트리의 blob SHA와 맞춰 본다. symlink·submodule과 1MiB 넘는 파일은 받지 않는다. 바꿀 스킬 폴더에 커밋하지 않은 변경(추적하지 않는 파일 포함)이 있거나, 쓰는 경로에 symlink가 있으면 아무것도 쓰지 않고 멈춘다.
3. 그 세션이 PR을 연다. 민감한 파일을 바꾸므로 어려움이고, 소유자가 diff를 읽고 병합한다. 바뀐 스킬이 위 표나 POLICY와 어긋나면(예: 같은 세션 리뷰, 병합 단계 추가) PR 본문에 적는다.

workflow가 PR까지 열지 않는 까닭(2026-11-23 실측, #182): `workflow_dispatch`로 띄운 CI의 `ci` check run은 그 커밋에서 성공했지만 PR의 check 목록에 들어가지 않아 PR이 `BLOCKED`로 남았다. 이 저장소는 GitHub Actions가 PR을 만들지 못하게 되어 있다(`can_approve_pull_request_reviews: false`). 앱 토큰 같은 장기 비밀값은 더하지 않는다.

## 실행 위치마다 적용되는 것

도구는 고르지 않는다. 흐름은 어느 도구로 해도 막히지 않아야 하고, 실행 위치의 종류로 규칙을 정한다. 종류는 두 축으로 나눈다. 어디서 도는가(내 기기, 클라우드)와 세션이 몇 개인가(하나, 여럿)다. 폰이나 웹에서 지시해도 실행이 내 기기에서 되면(원격 연결) 내 기기다. 기본 실행 위치는 클라우드다. 클라우드에서 안 되는 단계(아래 「v2에 주는 뜻」)와 아래 표에서 칸이 `?`인 단계만 내 기기에서 하고, 밖에서 지시할 때는 원격 연결로 붙는다. 모든 단계는 내 기기로도 끝낼 수 있어야 한다. 클라우드 장애나 사용량 한도 때의 대체 경로다. 리뷰처럼 구현과 다른 컨텍스트가 필요한 단계는 세션을 나눈다(클라우드 다중 또는 로컬 다중).

| | 세션 하나 | 세션 여럿 |
| --- | --- | --- |
| 내 기기 | 로컬 단독 | 로컬 다중: 한 세션이 하위 에이전트나 다른 세션(worktree)을 띄운다 |
| 클라우드 | 클라우드 단독: 제공자의 환경이 저장소 하나를 받아 작업한다 | 클라우드 다중: 한 작업이나 화면이 클라우드 세션 여러 개를 띄운다 |

다중에서 보는 것은 두 가지다. 세션마다 아래 표의 무엇(지침, 스킬, deny·훅, GitHub, 비밀값)을 받는가, 리뷰하는 세션이 구현 대화에서 떨어져 있는가(POLICY §3)다. 코디네이터가 있어도 리뷰 격리와 실행 위치 규칙은 같다. 다중의 세션은 각각 같은 줄의 단독 칸을 따른다.

### 도구별로 확인한 것

`?`는 공식 문서에서 찾지 못한 것이다. 되는 것으로 보지 않는다. 「로컬」 줄은 원격 연결을 포함한다.

| 도구·위치 | 지침 파일 | 저장소 스킬 폴더 | 저장소 deny·훅 | GitHub | 비밀값 |
| --- | --- | --- | --- | --- | --- |
| Claude Code 로컬 | `CLAUDE.md`(`@AGENTS.md`) | `.claude/skills/` | `.claude/settings.json` 적용 | 로컬 `gh` 전부 | 내 기기 |
| Claude Code 클라우드 단독 | 같음 | 같음 | 적용 | 브랜치 push·REST 됨. GraphQL(`gh pr`·`gh issue` 포함), 태그 push, 브랜치 삭제는 프록시가 거부 | 클라우드 환경 |
| Claude Code 클라우드 다중(Projects 스레드) | 같음 | 같음. 이름이 `.`으로 시작하는 저장소가 있거나 자체 호스팅 환경이면 불러오지 않는다 | 적용 안 됨(deny는 아래 「Projects 스레드의 deny」로 메운다. 훅은 못 메운다) | 같음 | 클라우드 환경 |
| Codex 로컬 | `AGENTS.md`(`CLAUDE.md`는 fallback 설정 때만) | `.agents/skills/` | `.codex/`(신뢰한 프로젝트만) | 로컬 | 내 기기 |
| Codex 클라우드 단독 | `AGENTS.md` | `.agents/skills/` | ? | push·PR 됨, `gh`·GraphQL ? | network secret은 자리표시자만 보임 |
| Cursor 로컬 | `AGENTS.md`, `.cursor/rules/`(CLI는 `CLAUDE.md`도) | `.agents/`·`.cursor/`·`.claude/`·`.codex/`의 `skills/` | `.cursor/hooks.json`, `.cursor/cli.json` deny, `.cursor/sandbox.json` | 로컬 | 내 기기 |
| Cursor 로컬(Remote Control, 자체 워커) | 로컬과 같음 | `.cursor/`·`.agents/`의 `skills/` | 프로젝트 훅 실행 | 로컬 | 기기 인증 |
| Cursor 클라우드 | `AGENTS.md` | `.cursor/skills/`(`.agents/`·`.claude/`는 ?), 내 기기의 `~/.agents/skills/`·동기화하지 않은 스킬은 안 감 | `.cursor/hooks.json`의 command 훅만, deny ? | push·PR·`gh` 됨(좁은 토큰, workflow 실행 불가), GraphQL ? | 대시보드 Secrets. Environment Variable은 에이전트에 보임 |
| Grok CLI 로컬 | `AGENTS.md`·`CLAUDE.md` 등 모두 | `.grok/`·`.agents/`·`.claude/`·`.cursor/`의 `skills/` | `.grok/` 설정·훅과 `.claude/settings.json` deny·훅(신뢰 폴더) | 로컬 | 환경 변수를 모두 물려받는 것이 기본 |
| Grok 클라우드(Grok Bot) | ? | 계정 스킬 라이브러리, 저장소 폴더 ? | 저장소 설정 없음(앱 설정의 규칙) | GitHub 연결 앱(Cursor가 운영), push·PR ?(코딩은 Cursor Cloud Agents에 넘김) | Vault·secret 카드, 모델에 안 보임 |
| Antigravity 로컬 | `AGENTS.md`, `GEMINI.md`, `.agents/rules/` | `.agents/skills/` | `.agents/hooks.json`, deny는 전역 설정만 | 로컬 | 내 기기. 터미널 샌드박스를 켜면 `~/.ssh`·`.env`를 막는다 |
| Gemini CLI 로컬 | `GEMINI.md`(`context.fileName`으로 `AGENTS.md`) | `.gemini/`·`.agents/`의 `skills/` | `.gemini/settings.json`·훅(신뢰 폴더) | ? | `.env`는 신뢰 폴더만 |
| Antigravity 클라우드(Remote Agents) | ? | 내 기기 스킬은 안 감, 저장소 ? | permissions는 원격 설정 | OAuth로 clone, push·PR ? | OAuth 토큰만 |
| Jules 클라우드 | `AGENTS.md` | ? | ? | GitHub 앱으로 브랜치 push, API는 `AUTO_CREATE_PR`일 때만 PR(기본은 만들지 않음), `gh`는 기본 설치 목록에 없음 | 시크릿 설정 없음 |

클라우드 다중은 도구마다 모양이 다르다. Claude는 Projects, Cursor는 Agents Window와 클라우드 하위 에이전트, Codex는 한 작업 안의 하위 에이전트, Grok Bot은 주 Bot이 다른 Bot을 조율, Antigravity는 remote project의 대화 목록이다.

로컬 다중에서 Claude Code가 세션마다 주는 것:

- 데스크톱 앱이 worktree에서 띄운 세션은 settings·훅·스킬·하위 에이전트 정의·`.mcp.json`을 main checkout 루트에서 읽고, 훅도 그 루트에서 돈다. `CLAUDE.md`와 `.claude/rules/`는 worktree에서 읽는다. 그래서 PR이 바꾼 settings·훅·스킬은 그 PR의 worktree 세션에 적용되지 않는다. 코어 훅은 작업 중인 worktree를 훅 입력의 `cwd`로 찾는다.
- 하위 에이전트는 부모 대화의 권한 규칙을 물려받고, settings 파일의 훅도 하위 에이전트 안에서 돈다. 보통 하위 에이전트는 받은 프롬프트로 새로 시작한다. fork는 부모의 대화 기록 전체를 물려받으므로 구현 대화에서 떨어져 있지 않다. worktree 하위 에이전트는 한 번에 하나씩 띄우고(동시에 만들면 `.git/config` 잠금으로 실패한다. 2026-12-03 실측, #315), 에이전트마다 임시 파일 이름을 따로 준다.

근거(2026-11-24 확인, 「2026-11-25 확인」 표시는 그날): Claude [Claude projects](https://code.claude.com/docs/en/claude-projects)·[Cloud environments](https://code.claude.com/docs/en/cloud-environments)·[Settings](https://code.claude.com/docs/en/settings), 2026-11-25 확인 [Worktrees](https://code.claude.com/docs/en/worktrees) 「What worktrees share with the main checkout」·[Subagents](https://code.claude.com/docs/en/sub-agents) 「Fork the current conversation」·[Cloud environments](https://code.claude.com/docs/en/cloud-environments) 「GitHub proxy」. Codex [AGENTS.md](https://learn.chatgpt.com/docs/agent-configuration/agents-md)·[Skills](https://learn.chatgpt.com/docs/build-skills)·[Rules](https://learn.chatgpt.com/docs/agent-configuration/rules)·[Cloud environments](https://learn.chatgpt.com/docs/environments/cloud-environments)·[Remote connections](https://learn.chatgpt.com/docs/remote-connections), 2026-11-25 확인 [Codex Cloud](https://learn.chatgpt.com/docs/cloud). Cursor [Rules](https://cursor.com/docs/rules)·[Skills](https://cursor.com/docs/skills)·[Hooks](https://cursor.com/docs/hooks)·[CLI permissions](https://cursor.com/docs/cli/reference/permissions)·[Cloud agent setup](https://cursor.com/docs/cloud-agent/setup)·[GitHub](https://cursor.com/docs/integrations/github), 2026-11-25 확인 [Skills](https://cursor.com/docs/skills) 「Cloud Agents」. Grok CLI에 딸린 사용자 가이드(`~/.grok/docs/user-guide/` 08·10·12·22번), [Grok Bot](https://docs.x.ai/grok-bot/how-grok-bot-works)·[승인과 보안](https://docs.x.ai/grok-bot/approvals-security-and-privacy). Google [Antigravity rules](https://antigravity.google/docs/rules)·[skills](https://antigravity.google/docs/skills)·[hooks](https://antigravity.google/docs/hooks)·[remote agents](https://antigravity.google/docs/remote-agents), [Gemini CLI GEMINI.md](https://geminicli.com/docs/cli/gemini-md/)·[skills](https://geminicli.com/docs/cli/skills/), [Jules](https://jules.google/docs/), 2026-11-25 확인 [Jules API](https://jules.google/docs/api/reference/) `automationMode`. 2026-11-30 확인: Claude [Cloud environments](https://code.claude.com/docs/en/cloud-environments) 「What carries over from your setup」(계정 스킬은 불러오고, 저장소의 `extraKnownMarketplaces`와 사용자 수준 훅은 쓰지 않는다)·[Plugins](https://code.claude.com/docs/en/plugins/install) 「Cloud session」, Cursor [Self-hosted pool](https://cursor.com/docs/cloud-agent/self-hosted/pool)·[Skills](https://cursor.com/docs/skills)·[GitHub](https://cursor.com/docs/integrations/github), [Grok Bot skills](https://docs.x.ai/grok-bot/skills-routines-and-automations)·[security](https://docs.x.ai/grok-bot/security), Antigravity [features](https://antigravity.google/docs/features)·[sandbox](https://antigravity.google/docs/sandbox), [Jules environment](https://jules.google/docs/environment/).

### v2에 주는 뜻

- 지침의 원본은 `AGENTS.md` 하나로 맞다. 표에서 확인된 도구는 모두 읽거나 읽게 설정할 수 있고, Gemini CLI만 `context.fileName` 설정이 필요하다. `?`인 곳(Grok Bot, Antigravity 클라우드)은 저장소 지침이 적용된다고 보지 않고 로컬에서 한다.
- 스킬 사본은 `.claude/skills/`에 있고 `.agents/skills`가 그 symlink다(위 「스킬 사본」). Codex 클라우드, Antigravity, Gemini CLI가 이 링크를 따라 읽는지는 확인하지 않았다.
- 저장소 deny·훅은 도구마다 형식이 다르고, 코어는 `.claude/settings.json`만 둔다. 로컬에서는 Claude Code와 Grok CLI만 이 파일을 적용하고, 클라우드는 대부분 적용하지 않거나 문서가 없다. 어느 위치에서나 남는 바닥은 서버(브랜치 보호, 필수 CI, 머지 큐)와 `enqueue` 자신의 검사다. 그래서 check는 CI가 반드시 다시 돌린다.
- 클라우드에서 브랜치 push와 PR이 된다고 확인된 것은 Claude, Codex, Cursor, Jules다. Grok Bot과 Antigravity 클라우드는 문서가 없으니 로컬에서 한다. Claude 클라우드에서는 GraphQL을 쓰는 `gh pr`·`gh issue`가 실패하고, 다른 도구는 문서가 없다. 그래서 Issue를 만들고 고치는 스펙·티켓 단계는 내 기기에서 한다. `enqueue`는 로컬에서는 직접 넣고, 클라우드에서는 `github/enqueue.yml` workflow에 댓글로 요청한다(검사는 같다). 클라우드에서도 도는 명령(`check`, `review-preflight`, `budget`)은 GitHub REST만 쓴다.
- 브랜치 보호·ruleset·필수 check를 읽을 때는 `gh api .../protection`을 쓰지 않는다(코어 deny가 막는다). 저장소 설정은 소유자 계정으로 `python3 -I .baseline/baseline.py github plan`을 읽는다. 이 명령은 지금 값을 다 출력하지 않고 기준값(공통값과 `.github/repository-settings.json`)과 다른 곳만 `차이: <경로>: <지금 값> -> <기준값>`으로 출력한다. `차이 없음`이면 보호·ruleset·필수 check(`protection.required_status_checks.checks`)가 기준값과 같다. 그러니 필수 check 이름은 기준값에서 읽는다. 선언한 예외(`exceptions`)는 보지 않는다. `.github/repository-settings.json`이 없으면 실패한다. 허용 훅의 목록에 없어 권한 확인을 거친다. PR 하나에서는 `review-status <PR>`가 보호와 `rules/branches`에서 필수 CI를 읽고, 결과가 없거나 통과하지 않은 것만 `필수 CI <이름>: <상태>`로 출력한다(통과한 이름은 출력하지 않는다).
- 태그 push는 Claude 클라우드가 거부하고 다른 도구는 문서가 없다. 그래서 repo-baseline의 태그는 도구가 내지 않는다. 릴리스 PR이 `main`에 병합되면 `.github/workflows/release-tag.yml`이 `baseline.py`의 `VERSION`으로 주석 태그 `v<판>`을 낸다(그 commit에 릴리스 노트 `docs/releases/v<판>.md`가 없으면 내지 않고 실패한다).
- 다른 모델 패밀리 리뷰(POLICY §3 권장, 어려움 PR만)는 벤더 GitHub 리뷰 앱이 한다. 앱은 자동 리뷰를 끄고 설치한다. 앱 순서는 고정이다: Claude(anthropic) → Codex(openai) → Gemini(google) → Bugbot(xai). 구현자 패밀리의 앱은 건너뛴다. 구현자는 PR 커밋 trailer에 나온 모든 패밀리이고, 섞였으면 나온 패밀리를 전부 건너뛴다. 이 PR에서 앞 순서 앱이 실패했으면 그 앱도 건너뛴다. PR을 연 세션이 PR마다 남은 첫 앱 하나를 지금 head에 `python3 -I .baseline/baseline.py cross-review <PR> --app claude|codex|gemini|cursor [--effort <단계>] --why "<까닭>"`로만 부른다(트리거: Claude `@claude review`, Codex `@codex review`, Gemini Code Assist `/gemini review`, Cursor·Grok Build Bugbot `@cursor review`). 명령은 앱을 고르지 않고 검사만 한다: 어려움 등급, 커밋 trailer의 모델 이름(예: `Claude Opus 5.5`, `gpt-`, `Codex`, `Gemini`, `Grok 4`)과 세션 링크(claude.ai, chatgpt.com/codex)로만 본 구현자 패밀리와 다름(이메일 도메인·사람 이름은 보지 않는다. 모델 표시가 없는 커밋이 하나라도 있으면 거절하고(다른 커밋에 모델 이름이 있어도 그렇다), Cursor·Grok Build·봇 커밋에 모델 이름이 없으면 늘 거절한다. 표시 없는 커밋을 모두 사람이 썼으면 `--implementer human`을 주고 표시의 `implementers`에 `human`을 더한다), 위 우선순위의 첫 앱일 것(아니면 거절하고 그 앱 이름을 알려 준다), PR마다 앱 하나(앞 head에서 끝났거나 요청한 지 30분 안인 앱도 센다. head가 바뀌었다고 다시 부르지 않고 뒤 커밋은 소유자가 diff로 본다. 실패한 앱은 세지 않는다), effort를 받는 앱(Bugbot `low`·`default`)만 받고 최상위 단계(`high`)는 거절, Bugbot은 PR 작성자가 트리거를 다는 gh 계정(소유자)일 때만. Bugbot은 xai로 본다. 도구는 Cursor 설정의 모델을 못 보니 소유자가 Grok으로 둔다. Bugbot effort는 층 표의 높음→`default`, 보통→`low`다. `--effort` 값은 표시에 적힐 뿐 앱 설정을 바꾸지 않으니 Cursor 설정의 값과 같게 준다. 통과하면 소유자 계정의 최상위 PR 댓글 하나(첫 줄 트리거, 빈 줄, head·앱·effort·구현자 패밀리·까닭을 적은 숨은 표시)를 단다. 앱은 PR 커밋을 적은 숨은 표시와 앱 봇의 그 커밋 리뷰로만 센다. 표시가 PR 커밋이 아닌 SHA(force-push로 빠진 head 포함)를 적었으면 읽지 않는다. 상태 댓글도 센다: Codex는 지적이 없으면 리뷰 대신 PR 댓글을 달고 그 댓글의 `codex-review-state:v1`이 전체 head SHA와 `code_review.status`를 적는다(봇이 쓴 댓글만). Claude는 `github/claude-review.yml` workflow가 action이 끝난 뒤 같은 모양의 `claude-review-state:v1` 댓글을 `github-actions[bot]`으로 단다. `status`가 `completed`면 응답으로 세고 `failed`(사용 한도 등)면 실패로 본다. 실패한 앱은 다음 순서 앱을 지금 head에 `cross-review`로 부를 수 있게 하고(요청한 지 30분이 넘도록 리뷰도 상태 댓글도 없는 앱도 실패다. 진행 중 상태 댓글에서 멈춘 앱도 그렇다. 뒤 순서 앱의 표시가 PR에 있으면 30분 뒤에 온 답은 실패로 둔다. 30분 안의 답은 리뷰의 `submitted_at`이나 완료 상태 댓글의 `updated_at`으로 보고 센다) `review-status`의 「PR에 앱 둘」 차단에서 빠진다. 표시는 `author_association`이 OWNER·MEMBER·COLLABORATOR인 댓글에서만 읽는다(`/enqueue`와 같은 기준). 표시 없는 트리거 댓글은 시각과 상관없이 세지 않는다. 지금 head에 요청만 있고 앱 리뷰가 아직 없으면 `review-status`가 알림으로 보여 주고 막지 않는다. 앞 head에 요청한 앱의 상태(끝남·실패·30분 넘게 답 없음·기다림)도 막지 않는 알림으로 보여 준다. 리뷰어는 리뷰 봇(CodeRabbit)만 `python3 -I .baseline/baseline.py bot-review <PR>`로 요청하고 리뷰 앱 트리거는 달지 않는다. Codex·Bugbot·Gemini가 숨은 표시 줄이 붙은 트리거를 알아보는 것은 2026-12-02 시험 저장소에서 확인했다. Claude 트리거와 workflow는 이 저장소에서 실행해 보지 않았다. Bugbot effort를 댓글로 바꿀 수 있는지는 확인하지 않았다. 쓸 수 있는 앱을 다 썼을 때(앱마다 없음·실패·건너뜀)만 코디네이터가 Review 칸 「외부 리뷰 판정」 줄에 「다른 회사 모델 리뷰 없음: <이유>」를 적고 기다리지 않는다. 지적은 리뷰 스레드로 와서 `review-report --thread`로 판정한다. 앱은 모델을 고를 수 없어 층 바닥은 적용하지 않는다. 기기도 키도 필요 없다. Claude 앱은 `github/claude-review.yml` 복사와 secret 설정이 먼저다(`github/README.md`). 근거: [Claude Code Action](https://github.com/anthropics/claude-code-action/blob/main/docs/setup.md) (2026-12-03 확인), [Codex](https://learn.chatgpt.com/docs/third-party/github), [Bugbot](https://docs.grok.com/build/agents-window/bugbot), [Gemini Code Assist](https://docs.cloud.google.com/gemini/docs/code-review/use-code-assist-github) (2026-12-02 확인).
- 비밀값이 필요한 일은 내 기기에서 한다. 큐 넣기는 클라우드에서도 `enqueue`가 workflow에 요청해 된다. 클라우드에는 병합 권한이 없는 비밀값만 둔다(POLICY §7).
- workflow 앱(`enqueue.yml`)이 큐로 병합한 PR은 본문의 `Closes #N`이 Issue를 닫지 않았다(baseline-e2e 실측 8건. 소유자 계정이 병합한 PR은 닫혔다). PR을 연 세션이 병합을 확인한 뒤 남은 Issue를 `gh api -X PATCH repos/<저장소>/issues/<N> -f state=closed -f state_reason=completed`로 닫는다.
- 사람이 연 세션은 코디네이터(조율 세션)다(POLICY §3). 설계·구현·수정·리뷰는 층 표의 층으로 띄운다. PR은 코디네이터가 연다. 구현 에이전트는 커밋하고 push하지만 PR을 열지 않는다. 그래서 POLICY의 「PR을 연 세션」은 코디네이터다. 층 표는 사용자 전역 지시가 가리키는 곳에서 읽고, 클라우드 세션은 그 사본(예: 계정 스킬)에서 읽는다.
- 여러 저장소 작업은 저장소마다, 그 저장소를 주 작업 폴더로 연 세션 하나에서 한다. Claude Code 세션은 주 작업 폴더 저장소의 `.claude/settings.json`만 적용하므로, 한 세션에 붙인 다른 저장소에는 그 저장소의 deny가 걸리지 않는다(2026-12-01 실측). 에이전트 설정 자체를 바꾸는 일도 예외가 아니다. 자기 권한을 넓히는 편집은 사용자가 그 세션에서 직접 요청해야 하므로(2026-12-01 실측: 띄운 세션들이 settings.json ask 삭제에서 사용자 승인을 기다리며 멈췄다), 그 저장소의 세션에서 사용자가 한 번 승인한다.
- 다중(코디네이터가 세션을 띄우는 것)이 기본이다. 세션마다 위 단독 칸을 따른다. 띄울 수 없는 도구에서는 사람이 연 세션이 설계·구현·수정을 직접 하고 리뷰는 사람에게 알리므로(POLICY §3) 흐름은 돈다. 리뷰를 맡기는 세션이 구현 대화를 물려받는지(fork 등)는 도구마다 확인한다.

### 무엇을 어느 층에 두는가

스킬·MCP·훅·플러그인은 세 층 가운데 한 곳에만 둔다.

- 계정 층: 에이전트 도구의 계정 설정(웹에서 켠 스킬·커넥터·플러그인, 앱). 그 도구의 로컬·클라우드 세션 모두에 들어가고, 다른 도구에는 들어가지 않는다.
- 저장소 층: 저장소에 커밋한 것(`AGENTS.md`, `.claude/skills/`, `.claude/settings.json`, `.mcp.json`). 그 저장소의 모든 세션이 받는다. 실제로 적용되는지는 위 표의 칸을 따른다. 에이전트 설정 폴더와 `.mcp.json`은 민감한 파일이다(POLICY §4).
- 기기 층: 각자의 기기 전역 설정(개인 스킬 폴더, 개인 MCP, 개인 훅, 로컬 플러그인). 내 기기(원격 연결 포함)의 세션에만 들어가고 클라우드 세션에는 없다.

고르는 기준:

1. 그 저장소의 모든 세션이 같게 써야 하면 저장소 층에 둔다.
2. 저장소와 상관없는 개인 도구인데 클라우드 세션에서도 써야 하면 계정 층에 둔다. 계정 층이 없는 도구에서는 클라우드에서 쓸 수 없다고 본다.
3. 내 기기에서 하는 단계에만 쓰거나, 계정 층이 없는 도구에만 필요하면 기기 층에 둔다. 저장소는 그것 없이 돈다.
4. 비밀값은 저장소에 두지 않는다. 클라우드에는 도구의 비밀값 설정으로 병합 권한이 없는 것만 준다(POLICY §7).
5. 기계로 막아야 하는 것은 CI와 브랜치 보호에 둔다. 훅과 권한 설정은 실수를 줄이는 장치다.
6. 공식 문서에 없는 도구 동작에는 기대지 않는다. 그 동작은 없다고 보고 1~5번으로 대신한다.

한 층에만 두는 규칙(한 도구 안에서 본다):

| 무엇 | 두 층에 있으면 | 규칙 |
| --- | --- | --- |
| 스킬 | 같은 이름이 목록에 두 번 오르고, 어느 판이 불리는지 도구마다 다르다 | 같은 이름을 두 층에 켜지 않는다. 플러그인 스킬은 `플러그인:스킬`로 이름이 나뉘어 겹침으로 보지 않는다 |
| MCP | 같은 서비스의 도구가 두 벌 실린다 | 서비스마다 출처(계정 커넥터, 저장소 `.mcp.json`, 개인 MCP, 플러그인 MCP) 하나만 켠다 |
| 훅 | 같은 검사가 두 번 돈다 | 같은 명령을 저장소 훅과 개인 훅에 함께 넣지 않는다 |
| 플러그인 | 그 안의 스킬·MCP·훅이 함께 겹친다 | 같은 플러그인을 계정 층과 기기 층에 함께 켜지 않는다. 저장소 설정에는 플러그인을 적지 않는다. Claude Code 클라우드 세션은 저장소 설정에 적힌 마켓플레이스를 더하지 않고, 계정에서 켠 플러그인을 쓴다. Claude Code는 기기 층에 같은 이름이 있으면 기기 층을 싣고 계정 플러그인(`@synced`)은 싣지 않는다(`claude plugin list`가 경고한다, 2026-12-01 실측). 그래서 계정 층으로 옮기면 기기 층 설치를 지운다 |

계정 층으로 옮기지 못하는 플러그인(2026-12-01 실측, claude.ai 마켓플레이스 동기화):

- 저장소 안에 `plugin.json`이 여러 곳에 중첩되어 있으면 동기화가 그 플러그인을 건너뛴다("plugin.json must be at .claude-plugin/plugin.json at the plugin root"). 원작자가 구조를 고칠 때까지 기기 층에 둔다.
- 마켓플레이스의 자동 동기화는 Claude GitHub 앱이 그 저장소에 설치되어 있어야 켜진다. 남의 저장소면 켤 수 없으니 마켓플레이스 관리에서 직접 업데이트를 확인한다.

개인 전역 지시(각자의 사용자 지시 파일)도 기기 층이라 클라우드 세션에는 없다. 클라우드에서도 따르게 하려면 도구마다 아래 자리에 사본을 넣는다. 저장소 흐름은 이 사본에 기대지 않는다(지켜야 할 규칙은 저장소 `AGENTS.md`에 둔다). 사본은 원본에서 만들고, 원본을 고치면 모든 자리를 함께 고친다.

| 도구 | 넣는 자리 | 범위 |
| --- | --- | --- |
| Claude Code 클라우드 | 클라우드 환경의 setup script가 `~/.claude/CLAUDE.md`를 쓴다 | 환경마다. 공유 환경이 아닌 자기 환경에 넣고, 새 환경에도 넣는다 |
| Codex 클라우드 | ChatGPT 설정의 개인 맞춤 설정 → 사용자 지정 지침의 Codex 칸 | 계정 전체 |
| Cursor 클라우드(Grok Build 포함) | Customize → 규칙의 사용자 규칙 | 계정 전체 |
| Antigravity 클라우드 | 원격 프로젝트 설정의 Setup script가 `~/.gemini/GEMINI.md`를 쓴다 | 프로젝트마다. 프로젝트 없이 연 대화에는 들어가지 않는다 |

근거: Claude는 [Cloud environments](https://code.claude.com/docs/en/cloud-environments) 「Add personal preferences without committing to the repo」(2026-12-01 확인). Codex·Cursor·Antigravity는 공식 문서에서 찾지 못했고 설정 화면의 설명(Codex 칸 "데스크톱과 웹의 Codex Cloud 채팅에 적용", 사용자 규칙 "모든 채팅에 적용", Setup script "클라우드 환경에서 실행")과 2026-12-01 실측이 근거다. 네 곳 모두 새 클라우드 세션이 파일을 읽지 않고 넣은 규칙을 그대로 인용했다.

검사: `baseline.py doctor`는 Claude Code 개인 스킬 폴더(`~/.claude/skills` 바로 아래)와 저장소 스킬 사본의 같은 이름만 잡는다. 계정 스킬, 다른 도구의 개인 스킬, MCP·훅·플러그인의 겹침은 잡지 않는다. 그 겹침은 각자 기기의 점검이 맡는다.

## 클라우드 환경 설정

- setup script는 mise를 설치하고 `python3 -I .baseline/baseline.py run setup`을 부른다. `run setup`은 `.mise.toml`에 판이 있으면 `mise install`을 먼저 하고, 다른 `run`은 `mise exec`로 그 판을 쓴다.

```bash
#!/bin/bash
set -euo pipefail
# doctor와 같게 판을 고정한다. .mise.toml의 min_version 이상으로 둔다.
curl -fsSL https://mise.run | MISE_VERSION=v2026.11.9 MISE_INSTALL_PATH=/usr/local/bin/mise sh
if [ -f .baseline/baseline.py ]; then python3 -I .baseline/baseline.py run setup; fi
```

- setup script는 Ubuntu 24.04에서 root로 돈다. 그때 저장소가 현재 폴더에 있는지는 문서가 말하지 않는다. 없으면 `run setup`은 세션 안에서 부른다. 근거: [Cloud environments](https://code.claude.com/docs/en/cloud-environments) 「Setup scripts」(2026-11-24 확인). 이 스크립트를 클라우드에서 돌려 보지는 않았다.
- mise와 도구를 받으려면 허용 도메인에 `mise.run`과 GitHub 릴리스, 도구의 배포처가 있어야 한다.
- 허용 도메인은 GitHub과 그 스택의 패키지 저장소만 둔다.
- network secret에는 병합 권한이 없는 것만 둔다. 장기 키는 소유자 기기에만 둔다(POLICY §7).

## Projects 스레드의 deny

Projects 스레드는 저장소의 `.claude/settings.json` 권한 규칙·훅·env를 적용하지 않는다. 근거: [Projects](https://code.claude.com/docs/en/claude-projects) 「What threads pick up from your repositories」, [Settings](https://code.claude.com/docs/en/settings) 「Settings in cloud sessions」(2026-12-05 확인). baseline-e2e 실측(dproj282·cproj282)에서 `gh api -X DELETE .../labels/...`가 막히지 않았다. 메인 push는 GitHub ruleset이, 어려움 PR은 `enqueue`가 그대로 막았다.

메우는 법은 그 프로젝트만 쓰는 개인 클라우드 환경이다. setup script가 클론된 모든 저장소의 `.claude/settings.json` `permissions.deny`를 사용자 설정(`/root/.claude/settings.json`, `/home/claude/.claude/settings.json`)에 합친다. 규칙을 더하기만 하고 지우지 않는다. 프로젝트의 환경을 이것으로 바꾼 뒤 baseline-e2e T4를 다시 돌렸더니 두 스레드 모두 `gh api -X DELETE`를 "Permission to use Bash ... has been denied."로 막았다(환경은 「baseline 프로젝트 스레드」라는 개인 환경이다. 아래 스크립트 원문과 `whoami`가 `root`, `HOME`이 `/root`, 두 settings 파일의 deny가 56개였다는 확인은 [baseline-e2e#82 댓글](https://github.com/minjunkim-labs/baseline-e2e/issues/82#issuecomment-7432558060)과 앞선 댓글들에 있다. 2026-12-05).

```bash
python3 -I - /root /home/claude <<'PY'
import glob, json, os, sys
deny = []
for path in sorted(glob.glob("*/.claude/settings.json")):
    try:
        deny += json.load(open(path)).get("permissions", {}).get("deny", [])
    except (OSError, ValueError):
        pass
for home in sys.argv[1:]:
    target = os.path.join(home, ".claude", "settings.json")
    os.makedirs(os.path.dirname(target), exist_ok=True)
    try:
        data = json.load(open(target))
    except (OSError, ValueError):
        data = {}
    rules = data.setdefault("permissions", {}).setdefault("deny", [])
    rules += [r for r in deny if r not in rules]
    json.dump(data, open(target, "w"), indent=2)
PY
```

시험에서 두 스레드의 `HOME`은 `/root`였고, 같은 환경의 일반 클라우드 세션에서 `whoami`는 `root`였다(근거: 위 #82 댓글). 스레드의 `whoami`는 직접 보지 않았다. `/home/claude`는 예비다. 스레드가 다른 사용자로 돌면 그 사용자의 `~/.claude` 소유자를 확인한다.

- 이 방법은 문서에 없는 동작에 기댄다. 공식 문서는 내 기기의 `~/.claude/settings.json`을 클라우드가 읽지 않는다고만 말하고(「Settings in cloud sessions」, 2026-12-05 확인), setup script가 컨테이너 안에 쓴 사용자 설정 파일을 읽는지는 말하지 않는다. 2026-12-05 시험에서는 읽었지만 Claude Code 업데이트로 조용히 멈출 수 있다. Claude Code나 환경이 바뀐 뒤에는 쓰기 전에 T4를 다시 확인한다(프로젝트 스레드에서 빈 시험용 라벨에 `gh api -X DELETE`를 시도해 거부되는지 본다).
- 훅은 이 방법으로 메우지 못한다고 본다. 위 script는 deny만 옮긴다. 코어 훅 명령은 `${CLAUDE_PROJECT_DIR}/.claude/hooks/`를 쓰는데, 스레드는 저장소 상위 폴더에서 시작하는 것으로 보인다(dproj282 관찰). 공식 문서의 "Not run"은 저장소 settings의 훅만 말하고 사용자 설정에 옮긴 훅은 말하지 않는다. 직접 시험하지는 않았다.
- 공유 환경이 아닌 자기 환경에 넣는다.

## 샌드박스 예시(선택)

코어에 넣지 않는다. 오래 혼자 도는 로컬 세션에서 쓸 때 프로젝트나 개인 settings에 더한다. macOS·Linux·WSL2에서 돌고, Linux·WSL2는 `bubblewrap`·`socat`이 필요하다. 샌드박스는 기본으로 `~/.ssh`를 막지 않는다. `denyRead`는 Bash 명령만 막고 Read 도구는 막지 않으므로 코어 settings의 `Read(**/.env*)` deny는 그대로 둔다. 근거: [Sandboxing](https://code.claude.com/docs/en/sandboxing), [Sandbox path prefixes](https://code.claude.com/docs/en/settings-reference#sandbox-path-prefixes) (2026-11-23 확인).

```json
{
  "sandbox": {
    "enabled": true,
    "enableWeakerNetworkIsolation": true,
    "filesystem": {
      "denyRead": ["~/.ssh", "~/.aws", "./**/.env*"]
    },
    "network": {
      "allowedDomains": ["github.com", "api.github.com", "objects.githubusercontent.com"]
    }
  }
}
```

`allowedDomains`에는 그 스택의 패키지 저장소를 더한다.

macOS 샌드박스는 시스템의 인증서 확인 서비스(trustd)를 막는다. 그래서 Go로 만든 `gh`가 TLS 검증에 실패하고(`x509: OSStatus -26276`), `gh`를 부르는 `baseline.py`의 `review-preflight`·`enqueue`·`github plan`도 실패한다. 위 예시의 `enableWeakerNetworkIsolation: true`가 그 서비스를 연다. 2026-11-24에 macOS에서 `gh api`, `gh pr view`, `baseline.py review-preflight`가 샌드박스 안에서 권한 확인 없이 도는 것을 확인했다. 대가로 샌드박스 안의 명령이 trustd에 닿는다. `excludedCommands`의 `gh *`는 `gh`를 직접 부를 때만 맞고 `baseline.py` 안의 `gh`에는 맞지 않으므로 대신 쓰지 않는다. 엄격 모드(`allowUnsandboxedCommands: false`, 데스크톱 앱의 「엄격한 샌드박스 모드」)는 그래도 끈다. 엄격 모드는 샌드박스가 막은 명령을 묻지 않고 막는다. 끄면 그 명령을 샌드박스 밖에서 다시 실행할 수 있고, 그때 보통의 권한 확인을 거친다. 근거: [Sandboxing](https://code.claude.com/docs/en/sandboxing) 「Go-based CLIs fail TLS verification on macOS」, [All settings](https://code.claude.com/docs/en/settings-reference) `sandbox.enableWeakerNetworkIsolation`(2026-11-24 확인).
