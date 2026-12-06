- 허용 훅이 PR을 받는 명령마다 `origin`이 `.claude/settings.json`의 훅 인자 `--repo <owner>/<name>`과 같은지 본다. `upgrade`가 `origin`에서 읽어 `--sha256` 옆에 쓰고, 빠졌으면(`origin`이 GitHub가 아님) 훅은 묻는 흐름으로 돌아가니 `origin`을 고친 뒤 `fix-settings`로 더한다.
  이전 판의 `review-preflight`는 이 인자를 모르니 이 판으로 올리는 `upgrade` PR은 이전 판 preflight 기준으로 한 번 어려움(소유자 병합)으로 나온다.
