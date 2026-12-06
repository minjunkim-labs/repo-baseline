- 허용 훅이 PR을 받는 명령마다 `origin`이 `.claude/settings.json`의 훅 인자 `--repo <owner>/<name>`과 같은지 본다. 인자가 없으면 훅은 `check`를 포함한 모든 명령에 답하지 않고(묻는 흐름), `check`는 이를 지적하지 않는다.
  이전 판 사본이 돌리는 `upgrade`는 `--repo`를 쓰지 않는다. 이 판으로 올린 뒤 새 사본으로 `python3 -I .baseline/baseline.py fix-settings`를 돌려 `origin`에서 읽은 값을 더한다(`origin`이 GitHub가 아니면 먼저 고친다).
  이전 판의 `review-preflight`는 이 인자를 모르니 이 판으로 올리는 `upgrade` PR은 이전 판 preflight 기준으로 한 번 어려움(소유자 병합)으로 나온다.
