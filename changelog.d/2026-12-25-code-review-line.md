- `review-report --file`이 지시문에 `코드 리뷰: <리뷰한 head의 40자 SHA>` 줄이 있는 하위 에이전트만 코드 리뷰로 센다. 지시문에 SHA만 있는 에이전트(실행이나 구현을 맡은 것 등)는 세지 않는다. Claude Code의 fork도 세지 않는다.
  `code-review`의 하위 에이전트 지시문마다 이 줄을 넣는다. 보안 리뷰의 `보안 리뷰: <40자 SHA>` 줄과 Codex의 이름(`review_<40자 SHA>`)은 그대로다. `AGENTS.md`의 관리 블록은 `upgrade`가 고친다. 손으로 옮길 파일은 없다.
