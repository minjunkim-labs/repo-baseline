- `review-preflight`의 문서 판정을 더 좁혔다. 경로의 한 부분이 점으로 시작하거나 `~`가 들었거나 점·공백으로 끝나는 파일, 지침 파일(`AGENT*.md`·`CLAUDE*.md`·`GEMINI*.md` 등), `.txt`, `.mdx`는 문서가 아니다.
  사이트 빌드가 `.md`를 코드로 돌리면(MDX, VitePress) 그 폴더를 `REVIEW.md` 「민감한 파일」에 손으로 더한다.
