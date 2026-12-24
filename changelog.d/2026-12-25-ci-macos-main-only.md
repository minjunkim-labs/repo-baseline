- `github/ci.yml`이 PR에서 macOS를 돌리지 않는다. macOS는 `main` push에서만 돈다. 이 파일을 복사한 레포는 `matrix.os` 줄과 그 위 주석, `push` 주석을 새 판으로 바꾼다.
  macOS에서 돌거나 배포하는 제품이면 PR에서도 macOS가 돌게 둔다.
