- `github/ci.yml`의 `jdx/mise-action` 고정값을 v5.6.0으로 올리고, `claude-review.yml`은 권한 없는 댓글에서 checkout을 건너뛰고, `merge-queue-dequeued.yml`은 댓글 응답을 로그에 찍지 않는다. 사본을 고치지 않았으면 다음 `upgrade`로 받고, 고친 사본은 손으로 맞춘다.
  클라우드 `enqueue`는 workflow의 답을 10초마다 본다(전에는 5초). 손으로 옮길 일은 없다.
