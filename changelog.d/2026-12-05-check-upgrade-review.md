- `check`가 `ci.yml`의 `python3 -I .baseline/baseline.py check` 단계를 보고, `enqueue`·`review-status`가 본문의 빈 「완료 기준」·「실행 확인」을 막는다(upgrade·Dependabot 예외 제외). 코어 `.gitattributes`에 `.claude/skills/** -whitespace`가 붙어 스킬 사본의 끝 빈 줄이 `git diff --check`를 깨지 않는다.
  `upgrade`는 repo-baseline을 `gh`로 못 읽으면 익명 `git`으로 읽고, 훅 고정은 관리 훅만 바꾼다.
  `enqueue` workflow 앱이 병합한 PR은 `Closes #N`으로 Issue가 닫히지 않으니 병합 뒤 직접 닫는다.
