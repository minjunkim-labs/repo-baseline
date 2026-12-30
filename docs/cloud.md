# 지정한 Issue 한 건을 클라우드에 맡기기

저장소 루트에서 실행한다. 새 판을 `init` 또는 `upgrade`로 받은 뒤 Git과 GitHub CLI가 필요하다. 자동으로 다음 Issue를 고르지 않는다. 사용자가 지정한 저장소·Issue와 실행 계정, 작업 중인 세션과 예약을 먼저 확인한다. 기존 작업이 있거나 인계가 불분명하면 [중단한 작업 절차](../WORKFLOW.md#중단한-작업을-이어-갈-때)를 따른다.

```sh
python3 -I .baseline/baseline.py cloud doctor
python3 -I .baseline/baseline.py cloud status "$issue"
python3 -I .baseline/baseline.py cloud prepare "$issue" --head "$main_sha"
python3 -I .baseline/baseline.py cloud claim "$issue" --head "$main_sha"
```

- `doctor`는 origin에서 읽고 쓰는 주소가 하나로 일치하는지, GitHub.com의 저장소 이름과 기본 브랜치가 맞는지, 로그인과 쓰기 권한이 있는지 확인한다. JSON의 `repo`, `login`, `main`을 요청과 대조한다.
- `status`는 Issue 상태와 작업 브랜치 SHA, 다른 번호 일치 브랜치 유무, 연결 흔적과 같은 브랜치의 모든 PR 번호를 보여 준다. 조회 성공은 작업을 시작할 권한을 주지 않는다.
- `prepare`와 `claim`은 깨끗한 main의 HEAD와 원격 main이 지정한 소문자 40자리 SHA와 일치해야 한다. 열린 Issue만 받는다. 번호가 들어간 브랜치, 열린 PR의 번호 언급, 타임라인의 연결이나 PR 참조, 같은 작업 브랜치의 PR 이력이 있으면 멈춘다. 병합 뒤 Issue가 열려 있고 브랜치가 없어도 다시 시작하지 않는다.
- `claim`만 GitHub REST로 `refs/heads/baseline/task-<번호>`를 해당 SHA에 한 번 생성한다. 생성 응답과 직후 재조회까지 확인해 종료 코드 0을 받은 호출만 한 실행을 시작한다. 이 브랜치를 origin에서 가져와 SHA를 대조하고 그대로 구현과 PR에 쓴다. push와 PR 직전에도 기존 작업을 다시 대조한다. [검사·리뷰·병합 절차](../WORKFLOW.md#맡긴-구현을-클라우드에서-끝내기)는 그대로 따른다.
- 비정상 종료, 시간 초과, 결과 유실 시 담당 요청을 반복하거나 브랜치를 지우거나 가져가서 작업하지 않는다. 요청 뒤 재검증에서 실패해도 브랜치가 남을 수 있다. 읽기만 하고 사용자에게 보고한다. 기기별 대화 식별자와 인증 정보는 전달하거나 게시하지 않는다.

병합 뒤 `python3 -I .baseline/baseline.py cloud finish "$issue" "$pr" --reviewed "$reviewed_sha"`로 확인한다. 같은 저장소의 해당 브랜치에서 main으로 병합한 PR 하나, 본문에서 HTML이나 백틱, 코드 블록보다 앞에 둔 독립된 `Closes #<번호>` 줄, 검토한 head, 병합 SHA, 원격 브랜치 삭제를 확인한다. JSON의 `state`는 Issue 상태다. 열려 있으면 [병합 확인 절차](../WORKFLOW.md#병합을-확인할-때)에 따라 따로 확인한다. 이 명령은 Issue를 닫거나 CI·리뷰를 대신 판정하지 않는다.

원자적으로 처리되는 부분은 같은 이름의 ref 생성뿐이다. 외부 실행, 번호나 연결이 없는 기존 작업, 조회 지연, PR 없이 수동 삭제한 브랜치는 판별하지 못할 수 있다. 반대로 단순 번호 언급도 시작을 막을 수 있다. 확인이 필요하면 쓰기를 멈춘다.
