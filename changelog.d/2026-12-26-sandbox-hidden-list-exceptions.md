- `docs/environments.md`의 샌드박스 안내에 자격 증명을 기본으로 숨기는 목록이 적용되지 않는 두 경우(파일시스템 격리를 끔, Linux·WSL2에서 `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB`을 설정)를 더한다.
  이 변수를 쓰는 Linux·WSL2 기기는 숨길 위치를 `sandbox.filesystem.denyRead`나 `sandbox.credentials.files`에 직접 적는다.
