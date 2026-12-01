---
name: with-neon
description: 채팅 창에만 있는 고성능 모델(Gemini Enterprise 채팅의 Gemini 4 Neon 등)에게 어려운 판단을 맡긴다. 사용자가 "/with_neon", "네온에게", "Neon 써서"라고 하거나, 같은 문제를 스스로 두 번 고쳐도 실패했거나, 까다로운 버그의 원인 분석·설계 검토·코드 리뷰처럼 깊은 추론이 필요할 때 쓴다. 단순 수정, 파일 검색, 빌드 실행에는 쓰지 않는다.
---

# with-neon — 채팅 모델과 같이 작업하기

Neon 은 채팅 창 안에만 있다. 파일을 못 열고 명령도 못 돌린다. 네가 파일을 골라 보내고, 답을 저장소에 반영하고, 빌드·테스트를 돌린다. 그 일은 모두 아래 도구가 한다. 채팅 페이지를 네가 직접 조작하지 않는다.

도구: `python3 __NB__` (아래에서 `NB` 로 줄여 쓴다. 실행할 때는 `python3 __NB__` 전체를 쓴다.)

모든 명령은 마지막 줄에 `NB_..._OK` 또는 `NB_..._STOP: <이유>` 를 찍는다. 마지막 줄만 보고 다음 행동을 정한다.

## 언제 쓰고 언제 안 쓰는가

| 쓴다 | 안 쓴다 |
|---|---|
| 사용자가 Neon 을 쓰라고 했다 | 한두 줄 고치면 되는 일 |
| 같은 테스트·빌드 실패를 네가 두 번 고쳐도 그대로다 | 파일 찾기, 이름 바꾸기 같은 기계적인 일 |
| 원인이 안 보이는 버그, 여러 파일에 걸친 설계 판단 | 빌드·테스트·기기 명령 실행 (네가 한다) |
| 중요한 변경의 리뷰 | 저장소 전체를 훑어야 하는 조사 |

## 순서

### 1. 채팅 준비

```bash
python3 __NB__ start
```

탭 열기, 새 채팅, 입력 방식 설정, 모델 지정을 한 번에 한다.

| 마지막 줄 | 할 일 |
|---|---|
| `NB_START_OK page=... mode=... model=...` | 2 로 간다 |
| `NB_START_STOP: LOGIN_NEEDED` | 사용자에게 "Orca 브라우저 탭에서 채팅에 로그인해 주세요" 라고 요청하고, 답을 받은 뒤 `start` 를 다시 실행한다 |
| `NB_START_STOP: NO_URL` | 처음 쓰는 환경이다. 사용자에게 새 채팅 주소를 묻고 `python3 __NB__ start --url "<주소>"` 를 실행한다 |
| `NB_START_STOP: MODEL_...` | 사용자에게 "채팅 화면에서 모델을 직접 골라 주세요" 라고 요청하고 2 로 간다 |
| 그 밖의 STOP | 그 줄을 사용자에게 보여 주고 멈춘다 |

서로 관계없는 새 작업을 시작할 때마다 `start` 를 다시 실행한다 (새 채팅이 열린다). 같은 작업의 후속 요청에서는 실행하지 않는다.

### 2. 작업 설명과 파일 목록 쓰기

`/tmp/neon-bridge/task.txt` 에 작업 설명을 쓴다. Neon 은 이 글과 보낸 파일만 본다. 아래 네 가지를 넣는다.

- 목표: 무엇이 되어야 하는가
- 제약: 바꾸면 안 되는 것 (공개 API, 테스트 파일 등)
- 지금까지: 네가 시도한 것과 그 결과
- 확인 방법: 어떤 명령이 통과해야 하는가

파일 목록을 두 개 쓴다. 경로는 저장소 기준 상대 경로, 한 줄에 하나.

- `/tmp/neon-bridge/files.txt` — Neon 이 **고쳐도 되는** 파일.
- `/tmp/neon-bridge/refs.txt` — Neon 이 **읽기만 하는** 파일. 실패하는 테스트 파일, 참고용 헤더·모듈, 사용자가 "바꾸지 마" 라고 한 파일은 전부 여기에 넣는다. 여기 넣은 파일을 Neon 이 고치려 하면 도구가 거부한다. 넣을 것이 없으면 빈 파일로 만든다.
- 두 목록을 합쳐 8개 이하로 고른다. 많이 보낼수록 느리고 답이 부정확해진다.
- 비밀값이 든 파일(`.env`, 키, 인증서)은 넣지 않는다.
- 작업 설명에는 네가 직접 확인한 사실만 쓴다. 오류 문구는 로그에서 그대로 복사한다. 추측을 사실처럼 쓰지 않는다.

리뷰·분석처럼 코드를 고치지 않는 일이면 작업 설명 끝에 이 문장을 넣는다:
`코드는 고치지 말고, 결과를 temp/neon-review.md 파일로 작성하라.`

### 3. 보내고 반영하기

`REPO` 는 저장소 최상위 폴더의 절대 경로다.

```bash
python3 __NB__ run --repo "REPO" --task-file /tmp/neon-bridge/task.txt --files-from /tmp/neon-bridge/files.txt --refs-from /tmp/neon-bridge/refs.txt --apply
```

이 명령은 길게는 20분 걸린다. 제한 시간을 25분 이상으로 준다. 네 도구가 그렇게 긴 제한 시간을 못 주면 명령 끝에 ` --timeout 500` 을 붙이고 제한 시간을 10분으로 준다. 그때 `WAIT_TIMEOUT` 이 나오면 `python3 __NB__ wait --timeout 500` 을 `NB_WAIT_OK` 가 나올 때까지 다시 실행하고, 이어서 `python3 __NB__ read`, `python3 __NB__ apply` 를 실행한다.

출력 중간의 `submit :`, `reply complete`, `--- note from the model ---` 줄은 진행 안내다. 판단은 마지막 줄로만 한다.

| 마지막 줄 | 할 일 |
|---|---|
| `NB_APPLY_OK id=... changes=N` | 저장소에 반영됐다는 뜻이다. 맞게 고쳤다는 뜻은 아니다. 4 로 간다 |
| `NB_APPLY_NEED id=... list=<파일>` | Neon 이 파일을 더 달라고 했다. `<파일>` 의 경로들을 `files.txt` 에 줄을 바꿔 덧붙이고, 3 의 명령에 `--followup --allow-missing` 을 붙여 다시 실행한다. 3번까지 |
| `NB_RUN_STOP: SUSPICIOUS_REPLY ... retry_task=<파일>` | 답이 잘렸거나 맞지 않는다. 3 의 명령에서 `--task-file` 을 `<파일>` 로 바꾸고 `--followup` 을 붙여 다시 실행한다. 2번까지 |
| `NB_RUN_STOP: NOT_SUBMITTED` | 사용자에게 "채팅 탭에서 보내기를 눌러 주세요" 라고 요청한 뒤 `python3 __NB__ wait`, `python3 __NB__ read`, `python3 __NB__ apply` 를 차례로 실행한다 |
| `NB_RUN_STOP: MODEL_CHANGED` | `python3 __NB__ start` 를 실행하지 말고, 사용자에게 모델이 바뀌었다고 알린다 |
| `NB_RUN_STOP: TOO_BIG` | `files.txt` 에서 덜 중요한 파일을 빼고 다시 실행한다 |
| 그 밖의 STOP | 그 줄을 사용자에게 보여 주고 멈춘다. 같은 요청을 다시 보내지 않는다 |

### 4. 확인하고 필요하면 되돌려 보내기

네가 빌드·테스트를 돌린다. 출력은 `/tmp/neon-bridge/test.log` 에 저장한다.

- 통과: 5 로 간다.
- 실패: 로그를 붙여 같은 채팅에 후속 요청을 보낸다 (아래 명령). 후속 요청은 처음 보낸 것을 빼고 **최대 3번**이다.
- 후속 요청 3번 뒤에도 실패하면: 더 보내지 않는다. 사용자에게 마지막 실패 로그의 요점과 `git diff --stat` 을 보여 주고 묻는다: "Neon 이 반영한 변경을 모두 되돌릴까요?" "되돌려" 라는 답이면 `python3 __NB__ restore --all` 을 실행한다 (이번 작업에서 반영한 것을 전부 되돌린다).

```bash
python3 __NB__ run --repo "REPO" --followup --task-file /tmp/neon-bridge/task.txt --files-from /tmp/neon-bridge/files.txt --refs-from /tmp/neon-bridge/refs.txt --log-file /tmp/neon-bridge/test.log --apply
```

### 5. 보고

사용자에게 알린다: Neon 이 바꾼 파일(`git diff --stat`), 테스트 결과, 왕복 횟수. 리뷰 작업이면 `temp/neon-review.md` 의 요점을 전한다.

## 규칙

- 한 번에 한 요청만 보낸다. 답을 받기 전에 다음 요청을 보내지 않는다.
- Neon 의 답을 네가 손으로 옮겨 적지 않는다. 반영은 `--apply` 가 한다.
- 커밋과 push 는 하지 않는다. 사용자가 한다.
- 되돌리기: `python3 __NB__ restore` 는 가장 최근 한 건, `python3 __NB__ restore --all` 은 이번 작업에서 반영한 전부를 되돌린다. 사용자가 요청할 때만 쓴다.
- `/tmp/neon-bridge/` 안의 `config.json`, `status.log`, `req-*`, `reply-*`, `backup-*` 는 도구가 쓰는 파일이다. 열거나 고치지 않는다.
- Neon 이 준 코드도 틀릴 수 있다. 테스트가 통과해야 끝난 것이다.
