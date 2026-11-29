- `review-status`는 필수 CI, 「남은 지적」, 등급별 Review 칸을 보고, 봇 리뷰는 시작 15분 안에만 기다린다(실패하거나 없으면 막지 않는다). `check`의 `.coderabbit.yaml` 검사는 `reviews:` 아래 `auto_review:`는 줄을 바꿔 쓰고, 값은 따옴표 없는 `enabled: false`(또는 `auto_review: {enabled: false}`)만 받는다.
  앞 항목의 손으로 옮길 일은 그대로다(`.coderabbit.yaml`에 `reviews.auto_review.enabled: false`와 `path_filters` 세 줄).
