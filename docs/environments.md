# 실행 환경

실행 위치마다 적용되는 것과 클라우드 환경, deny, 샌드박스 설정이다. 규칙은 [POLICY.md](../POLICY.md)가 정한다.

## 실행 위치마다 적용되는 것

도구는 고르지 않는다. 흐름은 어느 도구로 해도 막히지 않아야 하고, 실행 위치의 종류로 규칙을 정한다. 종류는 두 축으로 나눈다. 어디서 도는가(내 기기, 클라우드)와 세션이 몇 개인가(하나, 여럿)다. 폰이나 웹에서 지시해도 실행이 내 기기에서 되면(원격 연결) 내 기기다. 기본 실행 위치는 클라우드다. 클라우드에서 안 되는 단계(아래 「v2에 주는 뜻」)와 아래 표에서 칸이 `?`인 단계만 내 기기에서 하고, 밖에서 지시할 때는 원격 연결로 붙는다. 모든 단계는 내 기기로도 끝낼 수 있어야 한다. 클라우드 장애나 사용량 한도 때의 대체 경로다. 리뷰는 구현 대화를 물려받지 않는 하위 에이전트나 다른 세션이 한다.

| | 세션 하나 | 세션 여럿 |
| --- | --- | --- |
| 내 기기 | 로컬 단독 | 로컬 다중: 한 세션이 하위 에이전트나 다른 세션(worktree)을 띄운다 |
| 클라우드 | 클라우드 단독: 제공자의 환경이 저장소 하나를 받아 작업한다 | 클라우드 다중: 한 작업이나 화면이 클라우드 세션 여러 개를 띄운다 |

다중에서 보는 것은 두 가지다. 세션마다 아래 표의 무엇(지침, 스킬, deny·훅, GitHub, 비밀값)을 받는가, 리뷰하는 세션이 구현 대화에서 떨어져 있는가(POLICY §3)다. 다중의 세션은 각각 같은 줄의 단독 칸을 따른다.

### 도구별로 확인한 것

`?`는 공식 문서에서 찾지 못한 것이다. 되는 것으로 보지 않는다. 「로컬」 줄은 원격 연결을 포함한다.

도구는 지금의 공식 제품 이름으로 부른다. Cursor는 2026-11-30에 Grok Build가 됐다. Cursor 데스크톱 앱이 Grok Build 앱(주 화면이 Agents Window)이고, 옛 Grok CLI와 Cursor CLI(`agent`)를 합친 것이 Grok Build TUI(`grok`, 2.0부터)다. 앱의 설정 폴더는 `.cursor/` 그대로고, TUI의 설정 폴더는 `.grok/`이다. Gemini CLI는 Antigravity CLI(`agy`)로 바뀌는 중이다.

| 도구·위치 | 지침 파일 | 저장소 스킬 폴더 | 저장소 deny·훅 | GitHub | 비밀값 |
| --- | --- | --- | --- | --- | --- |
| Claude Code 로컬 | `CLAUDE.md`(`@AGENTS.md`) | `.claude/skills/` | `.claude/settings.json` 적용 | 로컬 `gh` 전부 | 내 기기 |
| Claude Code 클라우드 단독 | 같음 | 같음 | 적용 | 브랜치 push·REST 됨. GraphQL(`gh pr`·`gh issue` 포함), 태그 push, 브랜치 삭제는 프록시가 거부 | 클라우드 환경 |
| Claude Code 클라우드 다중(Projects 스레드) | 같음 | 같음. 이름이 `.`으로 시작하는 저장소가 있거나 자체 호스팅 환경이면 불러오지 않는다 | 적용 안 됨(deny는 아래 「Projects 스레드의 deny」로 메운다. 훅은 못 메운다) | 같음 | 클라우드 환경 |
| Codex 로컬(CLI·데스크톱 앱·IDE 확장) | `AGENTS.md`(`CLAUDE.md`는 fallback 설정 때만). 합쳐서 32 KiB(`project_doc_max_bytes`)까지만 읽는다 | `.agents/skills/` | `.codex/`(신뢰한 프로젝트만) | 로컬 | 내 기기 |
| Codex 클라우드 단독 | `AGENTS.md` | `.agents/skills/` | ? | push·PR 됨, `gh`·GraphQL ? | network secret은 자리표시자만 보임 |
| Grok Build 앱 로컬(옛 Cursor) | `AGENTS.md`, `.cursor/rules/` | `.agents/`·`.cursor/`·`.claude/`·`.codex/`의 `skills/` | `.cursor/hooks.json`과 `.claude/settings.json`의 훅(기본 켜짐), `.cursor/sandbox.json`, deny ? | 로컬 | 내 기기 |
| Grok Build 자체 워커(내 기기) | 로컬과 같음 | `.cursor/`·`.agents/`의 `skills/` | 프로젝트 훅 실행 | 로컬 | 기기 인증 |
| Grok Build 클라우드 | `AGENTS.md` | `.cursor/skills/`(`.agents/`·`.claude/`는 ?), 내 기기의 `~/.agents/skills/`·동기화하지 않은 스킬은 안 감 | `.cursor/hooks.json`의 command 훅만, deny ? | push·PR·`gh` 됨(좁은 토큰, workflow 실행 불가), GraphQL ? | 대시보드 Secrets. Environment Variable은 에이전트에 보임 |
| Grok Build TUI 로컬(`grok`) | `AGENTS.md`·`CLAUDE.md`, `.grok/rules/`·`.claude/rules/`·`.cursor/rules/` | `.grok/`·`.claude/`·`.cursor/`의 `skills/`(저장소 `.agents/skills/`는 ?, 개명 전 Grok CLI는 신뢰한 폴더에서 읽음, 2026-12-02 실측) | `.grok/hooks/`·`.claude/settings.json`·`.cursor/hooks.json`의 훅(신뢰한 프로젝트만), `.grok/config.toml`의 `[permission]`과 `.claude/settings.json`의 deny(신뢰한 프로젝트만) | 로컬 | 내 기기. 환경 변수를 모두 물려받고 `.envrc` 변수를 bash에 넣는 것이 기본 |
| Grok Bot 클라우드 | ? | 계정 스킬 라이브러리, 저장소 폴더 ? | 저장소 설정 없음(앱 설정의 규칙) | GitHub 연결 앱, push·PR ?(코딩은 Grok Build 클라우드에 넘김) | Vault·secret 카드, 모델에 안 보임 |
| Antigravity 로컬(앱·CLI·IDE) | `AGENTS.md`, `GEMINI.md`, `.agents/rules/`. 찾은 규칙은 모두 합친다(누적) | `.agents/skills/` | `.agents/hooks.json`, deny는 전역 설정만 | 로컬 | 내 기기. 터미널 샌드박스를 켜면 `~/.ssh`·`.env`를 막는다 |
| Gemini CLI 로컬(무료·개인 요금제는 2026-06-18에 Antigravity CLI로 대체) | `GEMINI.md`(`context.fileName`으로 `AGENTS.md`) | `.gemini/`·`.agents/`의 `skills/` | `.gemini/settings.json`·훅(신뢰 폴더) | ? | `.env`는 신뢰 폴더만 |
| Antigravity 클라우드(Remote Agents) | 연결한 저장소의 `AGENTS.md`·`GEMINI.md` | `.agents/skills` | 원격 권한 설정, 저장소 훅 ? | 개인 계정에서 OAuth로 clone, Review Changes에서 push, GitHub 플러그인으로 PR 생성 | 프로젝트별 네트워크 비밀값·환경 변수 |

[Remote Agents](https://antigravity.google/docs/remote-agents/)(2026-12-28 확인)는 연결한 저장소의 지침을 자동으로 읽는다. 저장소 연결과 플러그인 연결은 별개다. 웹·앱 화면에서 push할 수 있어도 무인 실행이 같은 권한을 가졌다고 보지 않는다. 원격 대화는 `agy --remote-agent --project="<프로젝트>"`로 시작하고 `agy --remote-agent --conversation=<대화 ID>`로 다시 연다. 내 기기의 대화를 원격에서 이어 여는 명령은 아니다.

클라우드 다중은 도구마다 모양이 다르다. Claude는 Projects, Grok Build는 Projects와 클라우드 하위 에이전트, Codex는 한 작업 안의 하위 에이전트, Grok Bot은 주 Bot이 다른 Bot을 조율, Antigravity는 remote project의 대화 목록이다.

로컬 다중에서 Claude Code가 세션마다 주는 것:

- 데스크톱 앱이 worktree에서 띄운 세션은 settings·훅·스킬·하위 에이전트 정의·`.mcp.json`을 main checkout 루트에서 읽고, 훅도 그 루트에서 돈다. `CLAUDE.md`와 `.claude/rules/`는 worktree에서 읽는다. 그래서 PR이 바꾼 settings·훅·스킬은 그 PR의 worktree 세션에 적용되지 않는다. 코어 훅은 작업 중인 worktree를 훅 입력의 `cwd`로 찾는다.
- 하위 에이전트는 부모 대화의 권한 규칙을 물려받고, settings 파일의 훅도 하위 에이전트 안에서 돈다. 보통 하위 에이전트는 받은 프롬프트로 새로 시작한다. fork는 부모의 대화 기록 전체를 물려받으므로 구현 대화에서 떨어져 있지 않다. worktree 하위 에이전트는 한 번에 하나씩 띄우고(동시에 만들면 `.git/config` 잠금으로 실패한다. 2026-12-03 실측, #315), 에이전트마다 임시 파일 이름을 따로 준다.

근거(2026-11-24 확인, 「2026-11-25 확인」 표시는 그날): Claude [Claude projects](https://code.claude.com/docs/en/claude-projects)·[Cloud environments](https://code.claude.com/docs/en/cloud-environments)·[Settings](https://code.claude.com/docs/en/settings), 2026-11-25 확인 [Worktrees](https://code.claude.com/docs/en/worktrees) 「What worktrees share with the main checkout」·[Subagents](https://code.claude.com/docs/en/sub-agents) 「Fork the current conversation」·[Cloud environments](https://code.claude.com/docs/en/cloud-environments) 「GitHub proxy」. Codex [AGENTS.md](https://learn.chatgpt.com/docs/agent-configuration/agents-md)·[Skills](https://learn.chatgpt.com/docs/build-skills)·[Rules](https://learn.chatgpt.com/docs/agent-configuration/rules)·[Cloud environments](https://learn.chatgpt.com/docs/environments/cloud-environments)·[Remote connections](https://learn.chatgpt.com/docs/remote-connections), 2026-11-25 확인 [Codex Cloud](https://learn.chatgpt.com/docs/cloud). Cursor [Rules](https://cursor.com/docs/rules)·[Skills](https://cursor.com/docs/skills)·[Hooks](https://cursor.com/docs/hooks)·[CLI permissions](https://cursor.com/docs/cli/reference/permissions)·[Cloud agent setup](https://cursor.com/docs/cloud-agent/setup)·[GitHub](https://cursor.com/docs/integrations/github), 2026-11-25 확인 [Skills](https://cursor.com/docs/skills) 「Cloud Agents」. Grok CLI에 딸린 사용자 가이드(`~/.grok/docs/user-guide/` 08·10·12·22번), [Grok Bot](https://docs.x.ai/grok-bot/how-grok-bot-works)·[승인과 보안](https://docs.x.ai/grok-bot/approvals-security-and-privacy). Google [Antigravity rules](https://antigravity.google/docs/rules)·[skills](https://antigravity.google/docs/skills)·[hooks](https://antigravity.google/docs/hooks)·[remote agents](https://antigravity.google/docs/remote-agents), [Gemini CLI GEMINI.md](https://geminicli.com/docs/cli/gemini-md/)·[skills](https://geminicli.com/docs/cli/skills/), [Jules](https://jules.google/docs/), 2026-11-25 확인 [Jules API](https://jules.google/docs/api/reference/) `automationMode`. 2026-11-30 확인: Claude [Cloud environments](https://code.claude.com/docs/en/cloud-environments) 「What carries over from your setup」(계정 스킬은 불러오고, 저장소의 `extraKnownMarketplaces`와 사용자 수준 훅은 쓰지 않는다)·[Plugins](https://code.claude.com/docs/en/plugins/install) 「Cloud session」, Cursor [Self-hosted pool](https://cursor.com/docs/cloud-agent/self-hosted/pool)·[Skills](https://cursor.com/docs/skills)·[GitHub](https://cursor.com/docs/integrations/github), [Grok Bot skills](https://docs.x.ai/grok-bot/skills-routines-and-automations)·[security](https://docs.x.ai/grok-bot/security), Antigravity [features](https://antigravity.google/docs/features)·[sandbox](https://antigravity.google/docs/sandbox), [Jules environment](https://jules.google/docs/environment/). 2026-12-08 확인: Codex [Best practices](https://learn.chatgpt.com/guides/best-practices)(CLI·IDE 확장·데스크톱 앱이 같은 설정 층을 쓴다)·[AGENTS.md](https://learn.chatgpt.com/docs/agent-configuration/agents-md) 「How Codex discovers guidance」(합친 크기가 `project_doc_max_bytes`, 기본 32 KiB에 닿으면 파일을 더 붙이지 않는다), Antigravity [Rules](https://antigravity.google/docs/rules) 「Where rules are stored」(앱·CLI·웹·IDE 확장·IDE에서 쓰고, `AGENTS.md`·`GEMINI.md`와 `.agents/rules/`에서 찾은 규칙을 모두 합친다). 위 날짜의 Cursor·Grok CLI 근거는 개명 전 문서다. 2026-12-26 확인: Grok Build [Cursor is now Grok Build](https://grok.com/news/cursor-is-now-grok-build)·[What's new](https://docs.grok.com/build/whats-new), 앱 [Rules](https://docs.grok.com/build/agents-window/rules)·[Skills](https://docs.grok.com/build/agents-window/skills)·[Hooks](https://docs.grok.com/build/agents-window/hooks)·[Third party hooks](https://docs.grok.com/build/agents-window/reference/third-party-hooks)·[Projects](https://docs.grok.com/build/agents-window/agent/projects)·[Pools](https://docs.grok.com/build/agents-window/cloud-agent/self-hosted/pool)·[GitHub](https://docs.grok.com/build/agents-window/integrations/github)·[Secrets](https://docs.grok.com/build/agents-window/cloud-agent/security-network), TUI [AGENTS.md](https://docs.grok.com/build/features/project-rules)·[Skills](https://docs.grok.com/build/features/skills-plugins-marketplaces)·[Hooks](https://docs.grok.com/build/features/hooks)·[Permissions](https://docs.grok.com/build/features/permissions)·[Settings reference](https://docs.grok.com/build/settings/reference)와 저장소의 사용자 가이드 [Permissions](https://github.com/xai-org/grok-build/blob/main/crates/codegen/xai-grok-pager/docs/user-guide/22-permissions-and-safety.md) 「Claude Code Compatibility」·「Read, Edit, and Grep Rules」·[Sandbox](https://github.com/xai-org/grok-build/blob/main/crates/codegen/xai-grok-pager/docs/user-guide/18-sandbox.md) 「Shell Environment Policy」, [Grok Bot](https://docs.grok.com/grok-bot/how-grok-bot-works). [Gemini CLI](https://geminicli.com/docs/cli/gemini-md/)(대체 안내), [Jules](https://antigravity.google/docs/migration/jules)(2026-11-11부터 읽기 전용, 2026-12-31 종료라 표에서 뺐다).

### v2에 주는 뜻

- 지침의 원본은 `AGENTS.md` 하나로 두는 것이 맞다. 표에서 확인된 도구는 모두 읽거나 읽게 설정할 수 있고, Gemini CLI만 `context.fileName` 설정이 필요하다. `?`인 곳(Grok Bot)은 저장소 지침이 적용된다고 보지 않고 로컬에서 한다. `AGENTS.md`가 커져 합친 크기가 32 KiB에 닿으면 Codex는 뒤 파일을 더 붙이지 않으므로 지침 파일은 짧게 둔다.
- 스킬 사본은 `.claude/skills/`에 있고 `.agents/skills`가 그 symlink다([skills.md](skills.md) 「스킬 사본」). Codex 클라우드, Antigravity, Gemini CLI가 이 링크를 따라 읽는지는 확인하지 않았다.
- 저장소 deny·훅은 도구마다 형식이 다르고, 코어는 `.claude/settings.json`만 둔다. 로컬에서 이 파일의 deny와 훅을 모두 적용한다고 문서에 있는 것은 Claude Code와 Grok Build TUI(신뢰한 프로젝트만)다. Grok Build 앱은 이 파일의 훅을 읽는다고 문서에 있지만 이 파일의 deny를 적용한다는 말은 찾지 못했다. Grok Build TUI는 규칙의 `~/`를 홈 폴더로 풀지 않고 글자 그대로 비교한다고 문서에 있다. 그래서 코어는 `Read(~/.ssh/**)`·`Read(~/.aws/**)` 옆에 `Read(**/.ssh/**)`·`Read(**/.aws/**)`를 함께 둔다. Claude Code는 프로젝트 설정의 `**/`를 작업 폴더 아래에서만 맞추므로([Permissions](https://code.claude.com/docs/en/permissions), 2026-12-26 확인) `~/` 꼴도 남긴다. Grok Build TUI를 쓰는 프로젝트가 홈 폴더의 다른 위치를 막을 때도 두 꼴을 함께 적는다. 코어 deny와 훅이 Grok Build에서 도는지는 돌려 보지 않았다. 클라우드는 대부분 적용하지 않거나 문서가 없다. 어느 위치에서나 적용되는 것은 서버(브랜치 보호, 필수 CI, 머지 큐)와 `enqueue` 자신의 검사다. 그래서 check는 CI가 반드시 다시 돌린다.
- 클라우드에서 브랜치 push와 PR이 된다고 확인된 것은 Claude, Codex, Grok Build다. Antigravity는 위 표의 연결과 해당 실행의 권한을 확인한다. Grok Bot은 로컬에서 한다. Claude 클라우드에서는 GraphQL을 쓰는 `gh pr`·`gh issue`가 실패하고, 다른 도구는 문서가 없다. 그래서 Issue를 만들고 고치는 스펙·티켓 단계는 내 기기에서 한다. 리뷰와 병합은 아래 「클라우드에서 이어 가기」를 본다.
- 브랜치 보호·ruleset·필수 check를 읽을 때는 `gh api .../protection`을 쓰지 않는다(코어 deny가 막는다). 저장소 설정은 소유자 계정으로 `python3 -I .baseline/baseline.py github plan`을 읽는다. 이 명령은 지금 값을 다 출력하지 않고 기준값(공통값과 `.github/repository-settings.json`)과 다른 곳만 `github: 차이: <경로>: <지금 값> -> <기준값>`으로 출력한다. `차이 없음`이면 보호·ruleset·필수 check(`protection.required_status_checks.checks`)가 기준값과 같다. 그러니 필수 check 이름은 기준값에서 읽는다. 선언한 예외(`exceptions`)는 보지 않는다. `.github/repository-settings.json`이 없으면 실패한다. 허용 훅의 목록에 없어 권한 확인을 거친다. PR 하나에서는 `review-status <PR>`가 보호와 `rules/branches`에서 필수 CI를 읽고, 결과가 없거나 통과하지 않은 것만 `필수 CI <이름>: <상태>`로 출력한다(통과한 이름은 출력하지 않는다).
- 태그 push는 Claude 클라우드가 거부하고 다른 도구는 문서가 없다. 그래서 repo-baseline의 태그는 도구가 내지 않는다. 릴리스 PR이 `main`에 병합되면 `.github/workflows/release-tag.yml`이 `baseline.py`의 `VERSION`으로 주석 태그 `v<판>`을 낸다(그 commit에 릴리스 노트 `docs/releases/v<판>.md`가 없으면 내지 않고 실패한다).
- 비밀값이 필요한 일은 내 기기에서 한다. 자동 병합 PR은 Claude Code 클라우드에서도 `enqueue`가 workflow에 요청해 된다(지목 병합은 로컬만, POLICY §5). 클라우드에는 병합 권한이 없는 비밀값만 둔다(POLICY §7).
- workflow 앱(`enqueue.yml`)이 큐로 병합한 PR은 본문의 `Closes #N`이 Issue를 닫지 않았다(baseline-e2e 실측 8건. 소유자 계정이 병합한 PR은 닫혔다). PR을 연 세션이 병합을 확인한 뒤 남은 Issue를 `gh api -X PATCH repos/<저장소>/issues/<N> -f state=closed -f state_reason=completed`로 닫는다.
- 여러 저장소 작업은 저장소마다, 그 저장소를 주 작업 폴더로 연 세션 하나에서 한다. Claude Code 세션은 주 작업 폴더 저장소의 `.claude/settings.json`만 적용하므로, 한 세션에 붙인 다른 저장소에는 그 저장소의 deny가 걸리지 않는다(2026-12-01 실측). 에이전트 설정 자체를 바꾸는 일도 예외가 아니다. 자기 권한을 넓히는 편집은 사용자가 그 세션에서 직접 요청해야 한다(2026-12-01 실측: 띄운 세션들이 settings.json ask 삭제에서 사용자 승인을 기다리며 멈췄다). 그래서 그 저장소의 세션에서 사용자가 한 번 승인한다.
- 다중에서는 세션마다 위 단독 칸을 따른다. 하위 에이전트를 띄울 수 없는 도구에서는 새 세션에서 `code-review`와 보안 리뷰를 하고, 그것도 안 되면 소유자에게 알린다. 리뷰를 맡기는 세션이 구현 대화를 물려받는지(fork 등)는 도구마다 확인한다.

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
| Grok Build 클라우드 | Customize → 규칙의 사용자 규칙 | 계정 전체 |
| Antigravity 클라우드 | 원격 프로젝트 설정의 Setup script가 `~/.gemini/GEMINI.md`를 쓴다 | 프로젝트마다. 프로젝트 없이 연 대화에는 들어가지 않는다 |

근거: Claude는 [Cloud environments](https://code.claude.com/docs/en/cloud-environments) 「Add personal preferences without committing to the repo」(2026-12-01 확인). Codex·Grok Build(확인 때 이름은 Cursor)·Antigravity는 공식 문서에서 찾지 못했다. 근거는 설정 화면의 설명(Codex 칸 "데스크톱과 웹의 Codex Cloud 채팅에 적용", 사용자 규칙 "모든 채팅에 적용", Setup script "클라우드 환경에서 실행")과 2026-12-01 실측이다. 네 곳 모두 새 클라우드 세션이 파일을 읽지 않고 넣은 규칙을 그대로 인용했다.

검사: `baseline.py doctor`는 Claude Code 개인 스킬 폴더(`~/.claude/skills` 바로 아래)와 저장소 스킬 사본의 같은 이름만 잡는다. 계정 스킬, 다른 도구의 개인 스킬, MCP·훅·플러그인의 겹침은 잡지 않는다. 그 겹침은 각자 기기의 점검이 맡는다.

## 클라우드에서 이어 가기

리뷰 스레드 조회 경로는 `CLAUDE_CODE_REMOTE=true`에 따라 달라진다. 큐 요청은 설치한 사본의 `python3 -I .baseline/baseline.py enqueue --help`에서 지원하는 경로를 먼저 확인한다. 클라우드에서는 기본 브랜치의 큐 workflow와 앱 설정이 필요하다.

| 작업 | Claude Code 클라우드 | 그 밖의 환경 |
| --- | --- | --- |
| 리뷰 스레드 읽기 | 프록시의 REST 경로(`ccr`) | GitHub GraphQL |
| 자동 병합 PR의 `enqueue` | [workflow](../github/README.md#클라우드에서-큐에-넣기)에 댓글로 요청 | 로컬에서는 직접 요청한다. 다른 클라우드에서는 설치한 판이 `--cloud`를 지원할 때만 이 옵션으로 댓글 요청을 보낸다. 미지원이면 보류한다(POLICY §5) |

- 조회가 막히면 PR 주소, 확인한 head, 완료한 검사와 막힌 단계를 정리한다. 다른 세션이나 사람에게 넘길 때는 기존 Issue를 사용하고, 없으면 먼저 만든다(POLICY §8). 조회 권한이 있는 기존 환경에서 기본 브랜치의 사본으로 `review-status <PR>`를 실행한다. 로컬 자원이 꼭 필요한 단계만 로컬로 넘긴다. head가 바뀌었으면 POLICY §5에 따라 다시 리뷰할 범위를 정한다.
- 요청 댓글을 남긴 뒤 시간 초과가 나면 댓글 번호로 답과 Actions 실행을 먼저 찾는다. 답이 없다고 요청을 반복하지 않는다.
- 클라우드에 병합 권한을 추가하거나 지목 병합을 요청하지 않는다. 소유자 병합은 POLICY §5를 따른다.

## 클라우드 실행과 브라우저 확인

시작 화면과 명령이 도는 곳은 다르다. 터미널이나 데스크톱 앱에서 시작해도 실행이 클라우드에서 되면 클라우드다. 아래는 [baseline-e2e](https://github.com/minjunkim-labs/baseline-e2e)(v2.15.2)에서 2026-12-29에 돌려 본 결과다. 적힌 시작 화면과 작업에서만 확인한 것이고, 다른 조합까지 된다는 뜻이 아니다.

| 도구 | 확인한 시작 화면 | 클라우드에서 확인한 것 | 승인이 필요했거나 확인하지 못한 것 |
| --- | --- | --- | --- |
| Claude Code 클라우드 | 대화형 CLI, 웹, 데스크톱 앱(원격 시작만 화면별로 확인) | 원격 시작, 병합 뒤 예약 없이 Issue 종료([#155](https://github.com/minjunkim-labs/baseline-e2e/pull/155)), 소유자 병합 앞에서 대기([#166](https://github.com/minjunkim-labs/baseline-e2e/pull/166)), Playwright | 나머지 결과는 어느 화면에서 시작했는지 구분하지 않음. 내장 브라우저는 확인하지 못함 |
| Codex 클라우드 | `codex exec --cloud`(원격 Linux에서 실행) | `review-report`([#170](https://github.com/minjunkim-labs/baseline-e2e/pull/170)), CI 실패 복구([#171](https://github.com/minjunkim-labs/baseline-e2e/pull/171)) | 이 시작 화면의 브라우저는 확인하지 못함 |
| Codex 클라우드 | 웹(기본 환경) | Playwright, 내장 브라우저 | `localhost` 접속에 승인 필요. GitHub 연결은 따로 해야 함 |
| Antigravity 클라우드 | 대화형 CLI(`agy --remote-agent`) | macOS 확인 인계와 변경 뒤 재확인([#165](https://github.com/minjunkim-labs/baseline-e2e/pull/165)), CI 실패 복구([#167](https://github.com/minjunkim-labs/baseline-e2e/pull/167)) | `--print`는 지원하지 않음. 이 시작 화면의 브라우저는 확인하지 못함 |
| Antigravity 클라우드 | 웹(Remote) | Playwright, 내장 브라우저 | 파일과 브라우저 사용에 승인 필요 |
| Grok Build 클라우드 | 없음 | 없음 | 시험 당시 구독 조건 때문에 돌리지 못함. 지원하지 않는다는 뜻이 아님 |

- 위 결과를 무인 실행의 근거로 쓰지 않는다.
- Mac이 꺼졌거나 오프라인일 때 이어지는지는 어느 도구에서도 확인하지 않았다.

브라우저는 실행 위치를 먼저 정한 뒤 일에 맞게 고른다.

1. 문서 읽기와 조회에는 브라우저를 쓰지 않는다.
2. 반복하는 QA와 레이아웃 확인은 클라우드의 Playwright Chromium으로 한다.
3. 화면을 살펴보며 찾는 일은 클라우드의 내장 브라우저로 한다. 없거나 오류로 쓸 수 없으면 Playwright로 한다. 승인이 거절됐으면 Playwright로 우회하지 않는다.
4. 로그인이 필요한 서비스는 커넥터를 먼저 쓴다.
5. Mac 앱이나 개인 브라우저 프로필은 그것이 꼭 필요한 단계에만 쓴다.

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

Projects 스레드는 저장소의 `.claude/settings.json` 권한 규칙·훅·env를 적용하지 않는다. 근거: [Projects](https://code.claude.com/docs/en/claude-projects) 「What threads pick up from your repositories」, [Settings](https://code.claude.com/docs/en/settings) 「Settings in cloud sessions」(2026-12-05 확인). baseline-e2e 실측(dproj282·cproj282)에서 `gh api -X DELETE .../labels/...`가 막히지 않았다. 메인 push는 GitHub ruleset이, 소유자 병합 PR(당시 이름은 어려움 PR)은 `enqueue`가 그대로 막았다.

메우는 법은 Default 클라우드 환경의 setup script다. 스크립트가 코어의 `permissions.deny`를 사용자 설정(`/root/.claude/settings.json`, `/home/claude/.claude/settings.json`)에 합친다. 규칙을 더하기만 하고 지우지 않는다. 다른 환경을 쓰는 프로젝트가 있으면 그 환경에도 넣는다.

setup script에 이미 있는 내용은 그대로 두고 그 뒤에 아래 블록을 더한다. `deny = [`와 `]` 사이에는 쓰는 판의 repo-baseline `core/.claude/settings.json`에 있는 `permissions.deny` 항목을 모두 그대로 옮긴다.

```bash
python3 -I - /root /home/claude <<'DENY_EOF'
import json, os, sys
deny = [
    # core/.claude/settings.json의 permissions.deny 항목
]
for home in sys.argv[1:]:
    owner = os.stat(home) if os.path.isdir(home) else None
    folder = os.path.join(home, ".claude")
    target = os.path.join(folder, "settings.json")
    os.makedirs(folder, exist_ok=True)
    try:
        with open(target) as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    rules = data.setdefault("permissions", {}).setdefault("deny", [])
    rules += [r for r in deny if r not in rules]
    with open(target, "w") as f:
        json.dump(data, f, indent=2)
    if owner:
        for path in (folder, target):
            os.chown(path, owner.st_uid, owner.st_gid)
DENY_EOF
```

- 규칙은 스크립트에 직접 적는다. 클론된 저장소에서 읽지 않는다. setup script의 결과는 캐시되어 같은 환경의 다른 세션이 다시 쓰므로, 저장소에서 읽으면 다른 저장소의 규칙이나 빈 목록이 남을 수 있다. 근거: [Cloud environments](https://code.claude.com/docs/en/cloud-environments) 「Environment caching」(2026-12-26 확인).
- 저장소가 코어 밖에 더한 `deny`는 스레드에 적용되지 않는다. 스레드에도 필요한 규칙은 목록에 더한다. 더한 규칙은 그 환경의 모든 저장소에 적용된다.
- 새 판이 코어의 `deny`를 바꾸면 환경의 목록도 바꾼다. `upgrade`는 클라우드 환경을 고치지 않는다.
- 바꾼 환경은 새 스레드부터 적용된다. 근거: [Projects](https://code.claude.com/docs/en/claude-projects)의 "Changes to instructions, repositories, and environment in **Project settings** reach new threads"(2026-12-26 확인).
- setup script는 환경에 속하므로 그 환경을 쓰는 모든 클라우드 세션과 예약 작업에 적용된다. 근거: 위 「Environment caching」. `main`에 직접 push하는 저장소의 작업도 막히므로, 그런 작업은 내 기기에서 한다.
- 확인하는 법: 프로젝트의 새 스레드에서 없는 라벨에 `gh api -X DELETE`를 한 번 시도한다. "Permission to use Bash ... has been denied."가 나오면 적용된 것이다. 2026-12-26에 Default 환경의 baseline-e2e 스레드(`root`, `HOME`은 `/root`)에서 확인했다([#512](https://github.com/minjunkim-labs/repo-baseline/pull/512) Evidence). 스레드가 다른 사용자로 돌면 그 사용자의 `~/.claude`에도 넣는다.
- 이 방법은 문서에 없는 동작에 기댄다. 공식 문서는 내 기기의 `~/.claude/settings.json`을 클라우드가 읽지 않는다고만 말하고(「Settings in cloud sessions」, 2026-12-05 확인), setup script가 컨테이너 안에 쓴 사용자 설정 파일을 읽는지는 말하지 않는다. 2026-12-26 시험에서는 읽었지만 Claude Code 업데이트로 조용히 멈출 수 있다. Claude Code나 환경이 바뀐 뒤에는 위 「확인하는 법」으로 다시 본다.
- 훅은 이 방법으로 메우지 못한다고 본다. 위 script는 deny만 옮긴다. 코어 훅 명령은 `${CLAUDE_PROJECT_DIR}/.claude/hooks/`를 쓰는데, 스레드는 저장소 상위 폴더에서 시작하는 것으로 보인다(dproj282 관찰). 공식 문서의 "Not run"은 저장소 settings의 훅만 말하고 사용자 설정에 옮긴 훅은 말하지 않는다. 직접 시험하지는 않았다.
- 공유 환경이 아닌 자기 환경에 넣는다.

## 샌드박스 예시(선택)

코어에 넣지 않는다. 오래 혼자 도는 로컬 세션에서 쓸 때 프로젝트나 개인 settings에 더한다. macOS·Linux·WSL2에서 돌고, Linux·WSL2는 `bubblewrap`·`socat`이 필요하다. 샌드박스는 Claude Code v2.1.341부터 `~/.ssh`, `~/.aws` 같은 자격 증명 위치를 명령이 읽지 못하게 기본으로 숨긴다. 파일시스템 격리를 끄면(`sandbox.filesystem.disabled`) 이 기본 목록도, 아래의 `denyRead`와 `sandbox.credentials.files`도 적용되지 않는다. Linux·WSL2에서 환경 변수 `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB`을 설정하면 기본 목록만 적용되지 않으므로, 숨길 위치를 `denyRead`나 `sandbox.credentials.files`에 직접 적는다. 기본으로 숨기는 위치라도 그 안에서 Claude Code를 시작하거나 쓰기를 허용하면(예: `filesystem.allowWrite`, `--add-dir`) 명령이 읽을 수 있다. Linux·WSL2에서는 `denyRead`에 적은 위치도 같다. 데스크톱 앱의 일부 세션은 숨기지 않으므로 예시의 `denyRead`에 `~/.ssh`와 `~/.aws`를 적는다. 그런 세션에서 다른 위치(예: `~/.config/gcloud`, `~/.gnupg`)도 숨기려면 개인 settings의 `sandbox.credentials.files`에 위치마다 `{"path": "<경로>", "mode": "deny"}`를 더한다. 공식 문서의 기본 목록에 없는 자격 증명(예: `gh`·npm·Docker·Kubernetes·HTTPS Git, macOS Keychain)과 환경 변수는 숨기지 않는다. 셸에 내보낸 토큰을 샌드박스 명령에서 없애려면 `sandbox.credentials.envVars`에 `{"name": "<변수 이름>", "mode": "deny"}`를 더한다. 그 변수로만 인증하는 명령(예: `GH_TOKEN`을 쓰는 `gh`)은 인증하지 못한다. 기본 목록, `denyRead`, `sandbox.credentials`는 모두 Bash 명령만 막고 Read 도구는 막지 않는다. 그래서 코어 settings의 `Read(**/.env*)` deny는 그대로 두고, 코어 deny에 없는 위치에는 기본으로 숨겨져도 `Read(~/.config/gcloud/**)`처럼 deny를 함께 더한다. 근거: [Sandboxing](https://code.claude.com/docs/en/sandboxing), [Sandbox path prefixes](https://code.claude.com/docs/en/settings-reference#sandbox-path-prefixes) (2026-11-23 확인), [Sandbox reference](https://code.claude.com/docs/en/sandbox-reference#credentials-hidden-by-default) 「Credentials hidden by default」·「Hidden credentials in Claude Desktop」, [Set up Bash sandboxing](https://code.claude.com/docs/en/sandbox-setup#protect-credentials) 「Deny access to your credentials」(2026-12-25 확인). 적용되지 않는 경우는 위 Sandbox reference와 [All settings](https://code.claude.com/docs/en/settings-reference#sandbox-filesystem-disabled) `sandbox.filesystem.disabled`, [Environment variables](https://code.claude.com/docs/en/env-vars#what-the-subprocess-environment-scrub-removes) 「What the subprocess environment scrub removes」(2026-12-26 확인).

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
