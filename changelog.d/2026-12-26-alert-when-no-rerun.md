- `github/main-ci-alert.yml`이 서버를 못 받은 실패에서 다음 시도가 시작되는지 최대 20분 보고, 시작되지 않으면 Issue를 연다. `rerun-unacquired.yml`이 꺼져 있으면 바로 연다.
  고치지 않은 사본은 `upgrade`가 바꾼다. 손으로 고친 사본은 원본에 맞춘다.
