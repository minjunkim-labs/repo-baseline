- `.claude/settings.json`에 남은 v1 ask 다섯 줄(`gh api *-X*`·`*--method*`·`*iX*`·`*=@*`·`*--input*`) 때문에 Issue·코멘트 쓰기마다 확인 창이 떴다. `upgrade`가 이 줄을 지우고, 빠진 코어 deny 줄(비밀값 파일을 `gh api` 본문으로 올리기 12줄과 `-iX DELETE` 같은 묶은 옵션 2줄 포함)을 더한다.
  이번 판으로 올릴 때는 옛 사본이 upgrade를 돌린다. 그래서 `check`가 실패하면 `python3 -I .baseline/baseline.py fix-settings`를 한 번 돌린다. 이 PR은 settings.json 차이 때문에 어려움이고, 소유자가 병합한다.
