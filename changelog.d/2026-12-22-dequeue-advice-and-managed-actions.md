- 머지 큐 이탈 댓글이 일시 실패 때 할 일을 맞게 안내한다(재실행이 아니라 다시 넣기). `github/dependabot.yml`은 복사한 workflow만 쓰는 action 둘을 `ignore`로 뺀다.
  손으로 옮길 일: `.github/dependabot.yml`의 github-actions 블록에 `ignore` 두 줄을 더한다. 이미 action 판을 올려 사본이 원본과 달라졌으면 `claude-review.yml`·`enqueue.yml`을 원본으로 되돌린다.
