- 소비 레포가 옮길 일: ops를 켠 레포는 `upgrade <태그>` 브랜치에서 `docs/agents/ops.md`의 `- 감시 대상 변경은 소유자가 한다.` 다음(`- 뺀 도구:` 줄 앞)에 새 `ops/ops.md`의 배포 확인·백업 복원 두 줄을 더한다.
  더하지 않으면 `check`가 실패하고, 더하면 그 upgrade PR은 upgrade 예외가 아니라 어려움이라 소유자가 병합한다.
