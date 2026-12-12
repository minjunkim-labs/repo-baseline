- `upgrade`가 관리 목록에서 빠진 에이전트 사본(`.claude/agents/*.md`)을 기록된 바이트와 같을 때 지운다. 고쳐져 있으면 그대로 두고 손으로 지우라고 알린다.
  이렇게 지운 사본은 `review-preflight`가 upgrade PR의 쉬움 예외로 센다(POLICY §3).
