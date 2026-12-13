- `enqueue.yml`이 `GITHUB_TOKEN`으로 큐에 넣지 않고 권한을 읽기로 줄인다. 클라우드에서 `enqueue`를 쓰는 저장소는 Actions 변수 `ENQUEUE_APP_CLIENT_ID`와 secret `ENQUEUE_APP_PRIVATE_KEY`를 넣는다(`github/README.md` 「큐 토큰」). 없으면 workflow가 `error`로 답한다.
  `ci.yml`(gate `if: ${{ !cancelled() }}`)·`claude-review.yml`(댓글마다 concurrency group)·`enqueue.yml`을 고친 사본은 `upgrade`가 바꾸지 않으니 손으로 맞춘다.
