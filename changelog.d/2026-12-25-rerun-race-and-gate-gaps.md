- `github/ci.yml`에서 다시 돌린 실행이 돌고 있는 새 커밋의 실행을 취소하지 않는다. 손으로 고친 사본과 직접 만든 CI workflow는 `cancel-in-progress`에 `github.run_attempt == 1` 조건을 더한다.
  `review-status`·`enqueue`는 리뷰 뒤 파일 권한(mode)만 바뀐 것도 다시 리뷰할 변경으로 본다. `REVIEW.md`가 자동 병합 코드 PR의 P2 처리 표기를 안내한다. `upgrade`는 원본이 그대로인 workflow 사본의 이름을 출력하지 않는다.
