- 손으로 할 일은 없다(upgrade만). 코어 훅이 `review-report --file`로 `git rev-parse --git-path baseline-review.md`가 가리키는 파일만 허용하고 `--file -`은 허용하지 않는다. 리뷰어의 `python3 -I <(git --no-replace-objects show --no-textconv origin/main:.baseline/baseline.py) …`도 그 사본이 고정값과 같으면 허용한다.
  에이전트 환경이 허용 목록 밖의 `GIT_*` 변수(예: `GIT_DIR`)를 정하면 git을 쓰는 이 명령들은 평소처럼 확인을 묻는다.
