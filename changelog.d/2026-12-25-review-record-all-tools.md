- `review-report --file`이 어느 도구에서나 리뷰의 실행 기록을 요구한다. 전에는 Claude Code 밖에서 확인을 건너뛰었다. Claude Code, Codex, Antigravity, Cursor, Gemini CLI, Grok CLI의 기록은 직접 읽는다.
  그 밖의 도구나 사람이 쓸 때는 `--no-record <까닭>`을 준다. Codex에서는 하위 에이전트 이름을 `review_<40자 SHA>`(뒤에 `_spec`처럼 붙여도 된다), `security_<40자 SHA>`로 짓고 `fork_turns`를 `none`으로 준다. 손으로 옮길 파일은 없다.
