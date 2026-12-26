- `docs/environments.md`의 샌드박스 안내에 자격 증명을 숨기는 설정이 적용되지 않는 경우를 더하고, Grok Build TUI의 deny·환경 변수 안내를 공식 문서대로 바로잡는다.
  Linux·WSL2에서 `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB`을 설정한 기기는 숨길 위치를 `sandbox.filesystem.denyRead`나 `sandbox.credentials.files`에 직접 적는다.
  Grok Build TUI를 쓰면 `~/.grok/config.toml`에 `Read(**/.ssh/**)`처럼 `~/`를 쓰지 않는 deny를 더한다.
