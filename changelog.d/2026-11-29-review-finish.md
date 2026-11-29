- 손으로 옮길 일: `.coderabbit.yaml`이 있으면 `reviews.auto_review.enabled: false`가 필요하다(`check`가 실패한다). 그 줄과 `reviews.path_filters` 세 줄(`github/README.md`)을 합친다. `upgrade`는 이 파일을 건드리지 않는다.
  새로 생긴 `review-status <PR>`와 `enqueue` 거부 메시지의 스레드 id 안내, `AGENTS.md` 관리 블록의 마무리 한 줄(`upgrade`가 바꾼다)도 함께 온다.
