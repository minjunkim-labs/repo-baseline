- 외부 도구의 제약을 설명하지 않는 주석을 `baseline.py`, 훅, `github/` 템플릿, `team/CODEOWNERS`, 테스트에서 지우고, 주석이 대신하던 이름을 뜻이 드러나게 바꾼다. 도구와 workflow의 동작은 그대로다. 변경 제한 기간의 예외로 소유자가 승인했다.
  훅과 원본 그대로인 workflow 사본은 `upgrade`가 옮긴다. `.coderabbit.yaml`과 `.gemini/config.yaml`은 주석만 달라서 옮기지 않아도 된다. 같은 PR에서 `baseline.py`의 겹친 코드를 지우고 문서 문장을 다듬었다. 명령의 동작과 규칙은 그대로이고 손으로 옮길 일은 없다.
