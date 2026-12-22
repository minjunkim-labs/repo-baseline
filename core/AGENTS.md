# 프로젝트 이름

한 줄로 이 저장소가 무엇인지 쓴다.

## 명령

`python3 -I .baseline/baseline.py run test`처럼 부른다. 이 칸은 `.baseline/commands.json`과 같아야 한다.

- setup: `N/A: 아직 정하지 않았다`
- check: `python3 -I .baseline/baseline.py check`
- test: `N/A: 아직 정하지 않았다`
- build: `N/A: 아직 정하지 않았다`

## 길잡이

| 경로 | 무엇 |
| --- | --- |
| `GLOSSARY.md` | 용어집. 새 용어는 여기에 먼저 쓴다 |
| `docs/agents/` | Matt 스킬이 읽는 트래커·라벨·도메인 문서 설정 |
| `docs/adr/` | 결정 기록(ADR) |
| `.mise.toml` | 툴체인 판. `run`이 이 판으로 돈다. mise 밖 도구는 이 아래에 판과 설치법을 쓴다 |
| `REVIEW.md` | 리뷰 기준. 리뷰할 때만 읽는다 |

## 병합

- 상시 지시: 문서·쉬움 PR은 리뷰가 끝나면 `python3 -I .baseline/baseline.py enqueue <PR> <리뷰한 head>`로 머지 큐에 넣는다. 소유자가 끄려면 이 줄을 지운다.

<!-- baseline:start -->
## 작업 방식

- 규칙은 repo-baseline의 [POLICY.md](https://github.com/minjunkim-labs/repo-baseline/blob/main/POLICY.md)다. 이 블록은 그 요약이다.
- 시작 전에 열린 PR과 Issue에서 같은 일을 찾는다. 있으면 그 PR을 잇거나 소유자에게 묻는다.
- 시작 전에 완료 기준(사용자나 호출자가 보게 될 결과)과 깨지면 안 되는 것을 정해 PR 본문 Summary에 쓴다. 완료 주장은 명령의 실제 출력이다.
- 리뷰 등급은 넷이다(POLICY §3).
  - 문서: 필수 CI만 본다.
  - 쉬움: 마크업 문서·바이너리·생성 파일뿐인 PR이다. 구현 대화를 물려받지 않는 하위 에이전트가 한 번 리뷰한다. 코드·설정·지침 파일을 바꾸면 어려움이다. 단 태그와 바이트가 같은 upgrade PR은 POLICY §3 예외로 쉬움이다.
  - 일반: `상시 지시(일반 등급)` 줄로 켠 저장소에만 있다. 리뷰는 어려움과 같고, POLICY §3 「일반 등급」 조건이 맞으면 `enqueue`로 넣는다.
  - 어려움: POLICY §3에 따라 고른, 구현 대화를 물려받지 않는 새 세션 하나가 Spec·Standards와 보안 관점을 본 뒤 소유자가 병합한다.
- 외부 리뷰 마무리까지가 PR을 연 세션의 일이다.
  - 어려움 PR은 push 뒤 리뷰 봇에 리뷰를 한 번 요청한다(방법은 POLICY §3. 2라운드부터는 다시 요청하지 않는다).
  - 다른 모델 패밀리 리뷰 앱의 호출 조건과 대기 시간은 POLICY §3을 따른다.
  - push 10~15분 뒤 `review-status <PR>`로 봇 리뷰와 열린 스레드를 본다. 리뷰어가 판정하지 않은 지적마다 판정해 `review-report`로 답한다. Review 칸은 손으로 쓰지 않는다.
  - `review-status`가 "병합 준비: 예"를 낼 때만 "병합 준비"라고 보고한다. "소유자 판단 대기"면 그대로 보고한다. 봇이 실패하거나 15분 넘게 안 끝나면 기다리지 않는다(POLICY §3).
- 사람이 연 세션은 조율한다. 설계·구현·수정·리뷰는 하위 에이전트·새 세션·headless 실행으로 띄우고, 판정·보고와 기계적 작업만 직접 한다(POLICY §3).
  - 리뷰어를 띄우기 전에 POLICY §3에서 고르는 순서와 headless 60분 제한을 읽는다.
  - 모델·effort 지정: POLICY §3의 모델 층과 effort를 사용자 전역 지시가 가리키는 층 표로 실제 모델과 effort로 바꿔 둘 다 명시한다. 층 표가 있고 모델을 바꿀 수 있으면 물려받기에 맡기지 않는다. 표가 없으면 부른 세션의 모델을 물려받는다. 모델이나 effort를 층 표대로 정할 수 없으면 정할 수 있는 값을 쓰고 실제 모델과 effort를 보고에 적는다.
  - 커밋 trailer와 바닥: 커밋 trailer는 프롬프트에 붙이지 않는다(띄운 에이전트가 자기 실제 모델 이름으로 쓴다). 층은 내리지 않는다. 실제 모델 층이나 effort가 리뷰 바닥보다 낮으면 리뷰하지 않고 사람에게 알린다.
- `grill-with-docs`, `wayfinder`, `to-spec`, `to-tickets`는 `/이름`으로 부르는 스킬이다. 무엇을 만들고 무엇이라 부를지 정할 일이 크면 이름을 대어 권하고, 사용자가 맡기면 `SKILL.md`를 읽고 진행한다.
- 이 블록은 repo-baseline이 관리한다. 고치지 않는다. 블록 밖은 프로젝트가 쓴다.

## 하지 않는 것

- 비밀값(`.env*`, 키, 토큰)을 읽거나 커밋하지 않는다. 커밋됐으면 먼저 키를 폐기한다.
- `main`에 직접 push하지 않는다. `enqueue`를 거치지 않고 병합하지 않는다.
- 우선순위·일정·내부 판단과 취약점 설명을 공개 Issue·PR·커밋에 쓰지 않는다.
- 브랜치 보호·저장소 설정·CI workflow를 사람 승인 없이 바꾸지 않는다.
<!-- baseline:end -->
