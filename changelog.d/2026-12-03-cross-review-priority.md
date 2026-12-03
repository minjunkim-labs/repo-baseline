- 다른 모델 패밀리 리뷰 앱을 고정 우선순위(Claude → Codex → Gemini → Bugbot)로 고른다. `--app claude`를 쓰려면 `github/claude-review.yml`을 `.github/workflows/claude-review.yml`로 복사하고(소유자가 병합), 소유자가 `claude setup-token`으로 만든 토큰을 secret `CLAUDE_CODE_OAUTH_TOKEN`으로 넣고 Claude GitHub 앱을 설치한다.
  `baseline.py`의 주석에 글자 그대로 들어 있던 U+2028이 소비 레포의 공백 검사를 깨뜨렸다. 이 판으로 `upgrade`하면 고쳐진다.
  요청한 지 15분이 넘도록 답이 없는 앱은 실패로 보고 다음 순서 앱을 부를 수 있다. `claude-review.yml`도 다시 복사한다.
