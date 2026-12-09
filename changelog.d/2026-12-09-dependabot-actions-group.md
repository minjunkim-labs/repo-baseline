- `.github/dependabot.yml`의 `github-actions` 블록 `groups`에 `codeql-action` 뒤로 `minor-and-patch`(`update-types: [minor, patch]`)를 더한다([github/dependabot.yml](../github/dependabot.yml)).
  CodeQL을 뺀 action의 minor·patch 올리기가 action마다 따로가 아니라 주마다 PR 하나로 온다(CodeQL은 그대로 `codeql-action` 묶음으로 온다). 등급은 그대로 어려움이고 소유자가 병합한다.
