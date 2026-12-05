- 소비 레포가 옮길 일: ops를 켠 레포는 `upgrade <태그>` 브랜치에서 `docs/agents/ops.md`의 `- 감시 대상 변경은 소유자가 한다.` 다음(`- 뺀 도구:` 줄 앞)에 새 `ops/ops.md`의 배포 확인·백업 복원 두 줄을 더한다.
  같은 PR에서 `AGENTS.md` 길잡이 표의 ops 줄을 `ops 규칙. 배포·migration·데이터 삭제·SDK·비밀값을 다룰 때 읽는다`로 바꾼다(관리 블록 밖이라 `check`는 보지 않는다).
  두 줄을 더하지 않으면 `check`가 실패하고, 더하면 그 upgrade PR은 upgrade 예외가 아니라 어려움이라 소유자가 병합한다.
