- `upgrade`와 `fix-settings`가 v1의 좁은 `gh api` ask 16줄도 지운다. 그 줄이 묻던 저장소 쓰기 가운데 되돌리기 어려운 것은 코어 deny(새 24줄 포함)가 막는다. Actions 변수·environment·deploy key·초대·Actions 권한은 `gh api`로 읽는 것도 막힌다.
  손으로 옮길 일: 이 16줄이 남은 레포만 한다. 이전 판 사본의 `upgrade`는 16줄을 남기므로 같은 브랜치에서 새 사본으로 `python3 -I .baseline/baseline.py fix-settings`를 돌리고 커밋한다. 그 PR은 upgrade 예외를 잃어 어려움이고 소유자가 병합한다.
