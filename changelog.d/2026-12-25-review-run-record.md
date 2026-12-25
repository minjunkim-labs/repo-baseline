- `review-report --file`이 Claude Code 세션에서 하위 에이전트의 실행 기록을 확인한다. 리뷰한 head의 40자 SHA를 본 기록이 없으면 Review 칸을 쓰지 않고, 있으면 「리뷰」 줄의 모델과 effort를 기록에서 채운다.
  리뷰 지시문에 그 SHA를 넣는다. 다른 세션이나 도구로 리뷰하면 `--no-record <까닭>`을 준다. 손으로 옮길 파일은 없다.
