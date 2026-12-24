- 등급이 자동 병합·소유자 병합 둘로 줄고 다른 모델 패밀리 리뷰와 리뷰 봇 요청이 없어진다(POLICY §3). 소유자가 먼저 CodeRabbit과 리뷰 앱(Claude·Codex·Gemini·Bugbot)의 자동 리뷰를 끄거나 앱을 저장소에서 뺀다(아래 설정 파일이 자동 리뷰를 끄고 있어서 먼저 지우면 켜진다).
  그 뒤 손으로 `.coderabbit.yaml`, `.gemini/config.yaml`, `.github/workflows/claude-review.yml`을 지우고, 소유자가 secret `CLAUDE_CODE_OAUTH_TOKEN`과 `patterns_allowed`의 `anthropics/claude-code-action@*`·`oven-sh/setup-bun@*`를 뺀다.
  `AGENTS.md`의 `상시 지시:` 줄에서 「문서·쉬움 PR」을 「자동 병합 PR」로, `상시 지시(일반 등급)` 줄은 `상시 지시(자동 병합)`으로 바꾼다. 열린 PR은 `review-report`로 Review 칸을 새 등급 이름으로 다시 쓰고, 소유자 병합 PR이면 「보안 리뷰」 칸도 채운다.
