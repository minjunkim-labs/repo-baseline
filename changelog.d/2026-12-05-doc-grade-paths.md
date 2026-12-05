- `review-preflight`의 문서 판정을 더 좁혔다. 점으로 시작하는 폴더 아래 파일, 지침 파일(`AGENTS*.md`·`CLAUDE*.md`·`GEMINI*.md` 등), `.txt`, `.mdx`는 문서가 아니다.
  사이트 빌드가 `.md`를 코드로 돌리면(MDX, VitePress) 그 폴더를 `REVIEW.md` 「민감한 파일」에 손으로 더한다.
