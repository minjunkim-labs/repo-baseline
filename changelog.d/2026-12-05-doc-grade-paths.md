- `review-preflight`의 문서 등급은 정한 경로만 받는다: `README*`·`CHANGELOG*`·`CONTRIBUTING*`, `changelog.d/`, `docs/`(`docs/agents/` 빼고)의 `.md`·`.rst`·`.adoc`.
  루트의 다른 문서(`POLICY.md` 등)와 `docs/agents/`는 이제 쉬움이다. 사이트 빌드가 `.md`를 코드로 돌리면(MDX, VitePress) 그 폴더를 `REVIEW.md` 「민감한 파일」에 손으로 더한다.
