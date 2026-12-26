- 보안 수정: 코어 deny에 `Read(**/.ssh/**)`와 `Read(**/.aws/**)`를 더했다. `upgrade`가 `.claude/settings.json`에 넣는다.
  클라우드 환경의 셋업 스크립트에 코어 deny를 옮겨 적었으면 이 두 줄도 손으로 더한다.
  프로젝트가 `Read(~/…)` deny를 따로 두었고 Grok Build TUI를 쓰면 같은 위치를 `Read(**/…)` 꼴로도 적는다.
