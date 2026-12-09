- `.github/dependabot.yml`의 `github-actions` 블록에 `minor-and-patch` 묶음을 옮겼다면 그 묶음에 `exclude-patterns: ["github/codeql-action/*"]`를 더한다([github/dependabot.yml](../github/dependabot.yml)).
  이 줄이 없으면 Dependabot이 패턴 없는 묶음을 와일드카드 패턴보다 먼저 골라 CodeQL action이 `codeql-action` 묶음에서 빠진다. 이 저장소 자체 설정에도 같은 묶음을 더한다.
