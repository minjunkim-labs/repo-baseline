- `no-comments` 스킬이 띄우는 pstack 에이전트 `comment-sicko`를 관리 파일 `.claude/agents/comment-sicko.md`로 배포한다. 전역 pstack 플러그인이 없으면 이 에이전트가 없어 `no-comments`가 실패했다.
  같은 이름의 `.claude/agents/comment-sicko.md`가 있으면 `upgrade`가 덮어쓴다. 프로젝트 에이전트면 먼저 이름을 바꾼다(`migrate`는 멈춘다).
