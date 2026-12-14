- `github/ci.yml`의 `jdx/mise-action` 고정값을 v5.6.0으로 올리고, `claude-review.yml`은 권한 없는 댓글에서 checkout을 건너뛰고, `merge-queue-dequeued.yml`은 댓글 응답을 로그에 찍지 않는다.
  v2.13.0 이상에서 원본과 같은 사본은 `upgrade`가 바꾼다. 이보다 옛 판에서 바로 올리거나 사본을 고쳤으면 `github/`의 변경을 `.github/workflows/`의 기존 사본에 손으로 반영한다.
  클라우드 `enqueue`는 workflow의 답을 10초마다 본다(전에는 5초). 손으로 옮길 일은 없다.
