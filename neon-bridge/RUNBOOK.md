# 실행 지침서 — neon-bridge (채팅 전용 모델을 Orca에서 쓰기)

> 한 줄 요약: 이 문서의 단계를 위에서부터 그대로 실행한다. 각 명령의 **마지막 줄**이 `NB_..._OK` 이면 다음 단계로 가고, `NB_..._STOP:` 이면 8장의 표에서 그 문구를 찾아 적힌 대로만 한다.

| 장 | 하는 일 | 사람이 필요한가 |
|---|---|---|
| 1 | 준비와 오프라인 점검 | 값 2개 받기 |
| 2 | 모의 채팅 페이지로 리허설 | 아니오 |
| 3 | 실제 채팅 페이지 연결, 모델 지정 | 로그인, 모델 이름 알려 주기 |
| 4 | 작업 한 건 처리 (반복) | 작업 내용 받기, 적용 승인 |
| 5 | 수동 방식 (브라우저 자동 조작이 안 될 때) | 붙여넣기·복사 |
| 6 | 끝났을 때 보고 | 아니오 |

## 0. 네가 할 일과 하지 않을 일

할 일: 단계를 순서대로 실행하고, 실제 출력의 마지막 줄을 "기대 출력"과 비교한다.

하지 않을 일. 하나라도 하게 되면 그 자리에서 멈춘다.

- 제품 저장소의 코드·테스트·설정을 네가 직접 고치지 않는다. 파일은 `nb.py apply` 만 고친다.
- `nb.py` 와 이 폴더의 파일을 고치지 않는다.
- 채팅 페이지에 직접 글자를 입력하지 않는다. 입력은 `nb.py` 가 한다.
- 로그인, 인증, 모델 선택을 대신 하지 않는다. 사용자에게 요청한다.
- `git commit`, `git push`, `git reset`, `git checkout -- <파일>` 을 실행하지 않는다.
- 이 폴더(키트)의 파일을 제품 저장소 안으로 복사하지 않는다.
- 기대 출력과 다를 때 원인을 조사하거나 다른 방법을 시도하지 않는다. 8장의 표에 없으면 멈추고 보고한다.
- 같은 요청을 두 번 보내지 않는다. `ALREADY_SENT` 가 나오면 8장을 따른다.

멈출 때 보고 형식: `단계 번호 / 실행한 명령 / 출력의 마지막 10줄`.

용어 세 개만 기억한다.

- **키트**: 이 문서가 들어 있는 폴더.
- **작업 폴더**: `nb.py` 가 요청·답·백업을 두는 곳. `/tmp/neon-bridge` 로 고정한다.
- **요청 번호(id)**: `nb.py pack` 이 요청마다 붙이는 6자리 값. 명령들은 가장 최근 번호를 스스로 기억하므로 따로 입력하지 않는다.

## 1. 준비

### S1.1 【질문】 값 2개 받기

사용자에게 아래를 그대로 묻고 답을 받는다.

> 1) 키트 폴더의 절대 경로를 알려 주세요. (RUNBOOK.md 가 들어 있는 폴더)
> 2) 작업할 제품 저장소의 절대 경로를 알려 주세요.

### S1.2 환경 파일 만들기

아래 명령에서 `KIT경로` 와 `REPO경로` 두 군데만 S1.1 의 답으로 바꿔서 실행한다.

```bash
mkdir -p /tmp/neon-bridge && printf 'export NB_KIT="%s"\nexport NB_REPO="%s"\nexport NB_WORK=/tmp/neon-bridge\n' "KIT경로" "REPO경로" > /tmp/neon-bridge/env.sh && . /tmp/neon-bridge/env.sh && ls "$NB_KIT/scripts/nb.py" "$NB_REPO/.git" > /dev/null && echo ENV_OK
```

- 기대 출력: `ENV_OK`
- 다르면: 경로가 틀렸다. S1.1 로 돌아가 다시 묻는다.

이후 모든 명령은 `. /tmp/neon-bridge/env.sh;` 로 시작한다. 빼먹지 않는다.

### S1.3 오프라인 점검

```bash
. /tmp/neon-bridge/env.sh; python3 "$NB_KIT/tests/test_nb.py" 2>&1 | tail -1
```

- 기대 출력: `OK`
- 다르면: 멈추고 보고한다.

### S1.4 도구 점검

```bash
. /tmp/neon-bridge/env.sh; python3 "$NB_KIT/scripts/nb.py" doctor
```

- 기대 출력 (마지막 줄): `NB_DOCTOR_OK browser=yes`
- `NB_DOCTOR_OK browser=no` 이면: Orca 터미널 밖이거나 Orca CLI 가 없다. 2~4장을 건너뛰고 **5장(수동 방식)** 으로 간다.

## 2. 모의 채팅 페이지 리허설

진짜 채팅을 건드리기 전에, 키트에 든 연습용 페이지로 Orca 내장 브라우저 조작이 이 PC 에서 되는지 확인한다. 연습용 페이지는 모델이 아니다. 정해진 형식으로 받은 파일을 그대로 돌려줄 뿐이다.

### S2.1 연습용 페이지 열기

```bash
. /tmp/neon-bridge/env.sh; "${ORCA_CLI_COMMAND:-orca-ide}" tab create --url "file://$NB_KIT/tests/mock_chat.html?shadow=1" --json
```

- 기대 출력: `"ok": true` 와 `"browserPageId": "<값>"` 이 보인다. 이 `<값>` 을 **모의 페이지 id** 로 기억한다.
- 다르면: 멈추고 보고한다.

### S2.2 페이지 등록

`모의페이지id` 를 S2.1 의 값으로 바꾼다.

```bash
. /tmp/neon-bridge/env.sh; NB_WORK=/tmp/neon-bridge/mock python3 "$NB_KIT/scripts/nb.py" setup --page 모의페이지id
```

- 기대 출력 (마지막 줄): `NB_SETUP_OK`

### S2.3 왕복 시험

```bash
. /tmp/neon-bridge/env.sh; NB_WORK=/tmp/neon-bridge/mock python3 "$NB_KIT/scripts/nb.py" selftest
```

- 기대 출력 (마지막 줄): `NB_SELFTEST_OK id=<번호> (text round trip is exact)`
- 다르면: Orca 내장 브라우저 조작이 이 PC 에서 안 된다. 멈추고 보고한다. 사용자가 원하면 5장으로 간다.

### S2.4 연습용 탭 닫기

```bash
. /tmp/neon-bridge/env.sh; "${ORCA_CLI_COMMAND:-orca-ide}" tab close --page 모의페이지id --json
```

- 기대 출력: `"ok": true`
- 다르면: 무시하고 다음으로 간다.

## 3. 실제 채팅 페이지 연결

### S3.1 【사람】 채팅 탭 준비 요청

사용자에게 아래를 그대로 보여 주고 "준비됨" 이라는 답을 기다린다.

> Orca 내장 브라우저 탭에서 다음을 해 주세요.
> 1) 채팅 페이지를 열고 로그인합니다. (Chrome 에 로그인해 둔 것은 Orca 브라우저에 적용되지 않습니다.)
> 2) **새 채팅**을 엽니다. 아무것도 입력하지 않은 상태로 둡니다.
> 3) 알려 주세요: (가) 그 채팅 탭 주소의 앞부분(예: `https://gemini.google.com`), (나) 쓰려는 모델 이름의 일부(예: Neon), (다) 화면에서 모델을 고르는 버튼에 지금 적혀 있는 글자(예: Auto, 자동).
> 다 되면 "준비됨" 과 함께 3) 의 세 값을 답해 주세요.

### S3.2 탭 목록에서 채팅 페이지 찾기

```bash
. /tmp/neon-bridge/env.sh; python3 "$NB_KIT/scripts/nb.py" pages
```

- 기대 출력: 줄마다 `<id>  <주소>  <제목>`, 마지막 줄 `NB_PAGES_OK count=<n>`
- S3.1 의 (가) 주소가 들어 있는 줄이 정확히 하나면 그 줄의 맨 앞 값을 **채팅 페이지 id** 로 쓴다.
- 그런 줄이 없거나 둘 이상이면: 목록을 사용자에게 보여 주고 어느 줄인지 묻는다. 추측하지 않는다.

### S3.3 페이지 등록

```bash
. /tmp/neon-bridge/env.sh; python3 "$NB_KIT/scripts/nb.py" setup --page 채팅페이지id
```

- 기대 출력 (마지막 줄): `NB_SETUP_OK`. 그 위에 `input : textbox '<입력창 이름>'` 이 보인다.
- `NB_SETUP_STOP: INPUT_NOT_UNIQUE` 이면: 출력에 나온 `textbox` 줄들을 사용자에게 보여 주고 어느 것이 프롬프트 입력창인지 묻는다. 답으로 받은 이름을 넣어 아래를 실행한다.

```bash
. /tmp/neon-bridge/env.sh; python3 "$NB_KIT/scripts/nb.py" setup --page 채팅페이지id --input-name "입력창 이름"
```

### S3.3a 모델 지정

먼저 모델 선택 버튼의 정확한 이름을 찾는다.

```bash
. /tmp/neon-bridge/env.sh; python3 "$NB_KIT/scripts/nb.py" inputs
```

- 출력의 `button` 줄 가운데 S3.1 의 (다) 글자가 들어간 줄을 찾는다. 없으면 `모델`, `모드`, `model`, `mode` 가 들어간 줄을 찾는다. 서비스에 따라 이 버튼을 "모드"라고 부르기도 한다. 같은 것이다.
- 그런 줄이 정확히 하나면, 그 이름에서 (다) 글자가 **들어 있지 않은** 연속된 한 토막을 그대로 복사해 `버튼이름일부` 로 쓴다. 토막은 낱말 두 개 정도면 된다.
  - 예 1: 이름이 `모드 선택 도구 열기, 현재 자동 모드 사용 중`, (다) 가 `자동` → `모드 선택`
  - 예 2: 이름이 `Open mode picker, current mode Auto`, (다) 가 `Auto` → `Open mode picker`
  - 이유: 모델을 바꾸면 (다) 부분이 새 모델 이름으로 바뀌므로, 바뀌지 않는 부분으로 버튼을 찾아야 한다.
- 하나가 아니면: `button` 줄들을 사용자에게 보여 주고 어느 것이 모델 선택 버튼인지 묻는다.

`모델이름일부` 는 S3.1 의 (나) 값이다. 낱말 단위로 맞춰 본다. 이름이 비슷한 모델이 여러 개면(예: `Neon` 과 `Neon Lite`) 구별되는 이름 전체를 사용자에게 받아 쓴다.

```bash
. /tmp/neon-bridge/env.sh; python3 "$NB_KIT/scripts/nb.py" model --menu "버튼이름일부" --pick "모델이름일부"
```

| 마지막 줄 | 다음 행동 |
|---|---|
| `NB_MODEL_OK verified=yes` | S3.4 로 간다. 이후 보낼 때마다 모델이 그대로인지 자동으로 확인한다. |
| `NB_MODEL_OK verified=no` | 골랐지만 화면에서 확인하지 못했다. 사용자에게 "채팅 화면의 모델이 원하는 모델로 바뀌었는지 확인해 주세요" 라고 묻고 "확인" 을 받은 뒤 S3.4 로 간다. |
| `NB_MODEL_STOP: MODEL_NOT_FOUND` | 출력에 나온 메뉴 항목들을 사용자에게 보여 주고 어느 것을 고를지 묻는다. 받은 이름으로 위 명령을 한 번 다시 실행한다. |
| 그 밖의 STOP | 사용자에게 "모델을 직접 골라 주세요" 라고 요청하고 "골랐음" 을 받은 뒤 S3.4 로 간다. |

### S3.4 왕복 시험 (실제 모델)

```bash
. /tmp/neon-bridge/env.sh; python3 "$NB_KIT/scripts/nb.py" selftest
```

- 기대 출력 (마지막 줄): `NB_SELFTEST_OK id=<번호> (text round trip is exact)` → 4장으로 간다.
- `NB_SELFTEST_STOP: SELFTEST_MISMATCH ...` 이면: 입력창에 붙여 넣는 방식이 글자를 바꾼다. S3.5 로 간다.
- 그 밖의 STOP 이면: 8장의 표를 따른다.

### S3.5 (S3.4 가 MISMATCH 일 때만) 파일 첨부 방식으로 바꾸기

프롬프트를 입력창에 넣지 않고 텍스트 파일로 첨부하는 방식이다.

먼저 사용자에게 새 채팅을 열어 달라고 요청한다. 그다음:

```bash
. /tmp/neon-bridge/env.sh; python3 "$NB_KIT/scripts/nb.py" inputs
```

- 출력의 `button` 줄들을 사용자에게 보여 주고 묻는다: "파일 첨부를 여는 버튼 이름은 무엇입니까? 그 버튼을 누르면 메뉴가 뜨고 그 안에서 한 번 더 골라야 합니까?"
- 버튼 하나로 바로 파일 선택 창이 뜨는 경우:

```bash
. /tmp/neon-bridge/env.sh; python3 "$NB_KIT/scripts/nb.py" setup --upload-name "첨부 버튼 이름"
```

- 메뉴를 먼저 열어야 하는 경우:

```bash
. /tmp/neon-bridge/env.sh; python3 "$NB_KIT/scripts/nb.py" setup --upload-menu "메뉴 여는 버튼 이름" --upload-name "메뉴 안의 파일 업로드 항목 이름"
```

- 기대 출력 (마지막 줄): `NB_SETUP_OK`. 그 위의 `upload :` 줄에 방금 준 이름이 보인다.
- 첨부 방식은 한 번 정하면 `setup` 을 다시 실행해도 유지된다. 입력창 방식으로 되돌리려면 `setup --no-upload` 를 쓴다.
- 그다음 S3.4 의 `selftest` 를 다시 실행한다. 또 STOP 이면: 자동 방식을 포기한다. 멈추고 보고한다. 사용자가 원하면 5장으로 간다.

## 4. 작업 한 건 처리

### S4.1 【질문】 작업 내용 받기

사용자에게 묻는다.

> 1) 모델에게 시킬 작업을 적어 주세요.
> 2) 모델에게 보여 줄 파일 경로를 저장소 기준 상대 경로로 적어 주세요. (고칠 파일 + 참고할 파일)
> 3) 적용 뒤 확인용으로 돌릴 빌드/테스트 명령이 있으면 적어 주세요. 없으면 "없음".

### S4.2 저장소 상태 확인

```bash
. /tmp/neon-bridge/env.sh; git -C "$NB_REPO" status --short | head -20; echo STATUS_DONE
```

- 기대 출력: `STATUS_DONE` 한 줄만 (바뀐 파일 없음).
- 다른 줄이 있으면: 사용자에게 그 목록을 보여 주고 "커밋하지 않은 변경이 있습니다. 그대로 진행할까요?" 라고 묻는다. "진행" 이라는 답이 없으면 멈춘다.

### S4.3 작업 내용과 파일 목록 저장

S4.1 의 답 1) 을 `/tmp/neon-bridge/task.txt` 에, 답 2) 의 경로를 한 줄에 하나씩 `/tmp/neon-bridge/files.txt` 에 저장한다. 사용자가 쓴 글자를 바꾸지 않는다.

```bash
. /tmp/neon-bridge/env.sh; wc -l /tmp/neon-bridge/task.txt /tmp/neon-bridge/files.txt
```

- 기대 출력: 두 파일의 줄 수가 보인다. `files.txt` 는 1 이상.

### S4.4 묶기

```bash
. /tmp/neon-bridge/env.sh; python3 "$NB_KIT/scripts/nb.py" pack --repo "$NB_REPO" --task-file /tmp/neon-bridge/task.txt --files-from /tmp/neon-bridge/files.txt
```

- 기대 출력 (마지막 줄): `NB_PACK_OK id=<번호>`

### S4.5 보내고 답 받기

```bash
. /tmp/neon-bridge/env.sh; python3 "$NB_KIT/scripts/nb.py" ask
```

- 이 명령은 최대 20분 걸린다. 명령 제한 시간을 25분(1,500,000 ms) 이상으로 준다. 도구가 그만큼 긴 제한 시간을 허용하지 않으면 `ask` 대신 `send`, `wait`, `read` 를 이 순서로 따로 실행한다. `wait` 가 제한 시간에 걸려 끊기면 `wait` 만 다시 실행한다 (`send` 는 다시 실행하지 않는다).
  - `send` 기대 출력: `NB_SEND_OK id=<번호>` / `wait`: `NB_WAIT_OK id=<번호>` / `read`: `NB_READ_OK id=<번호>`
- 기대 출력 (마지막 줄): `NB_ASK_OK id=<번호>`

### S4.6 답 검사 (아무것도 쓰지 않음)

```bash
. /tmp/neon-bridge/env.sh; python3 "$NB_KIT/scripts/nb.py" check --diff
```

마지막 줄에 따라 간다.

| 마지막 줄 | 다음 행동 |
|---|---|
| `NB_CHECK_OK id=... changes=N` | S4.7 로 간다. |
| `NB_CHECK_NEED id=... list=<파일>` | 모델이 파일을 더 달라고 한 것이다. S4.6a 로 간다. |
| `NB_CHECK_STOP: SUSPICIOUS_REPLY ... retry_task=<파일>` | 답이 잘렸거나 맞지 않는다. S4.6b 로 간다. |
| 그 밖의 `NB_CHECK_STOP:` | 8장의 표를 따른다. |

### S4.6a 【사람 승인】 모델이 요청한 파일 추가로 보내기

출력에 나온 요청 파일 목록을 사용자에게 보여 주고 묻는다.

> 모델이 위 파일을 더 보여 달라고 합니다. 보내도 될까요? ("보냄" 이라고 답하면 진행합니다.)

"보냄" 이라는 답을 받은 뒤에만 실행한다. `번호` 를 방금 `NB_CHECK_NEED id=` 뒤의 값으로 바꾼다.

```bash
. /tmp/neon-bridge/env.sh; echo >> /tmp/neon-bridge/files.txt; cat /tmp/neon-bridge/need-번호.txt >> /tmp/neon-bridge/files.txt && python3 "$NB_KIT/scripts/nb.py" pack --repo "$NB_REPO" --followup --allow-missing --task-file /tmp/neon-bridge/task.txt --files-from /tmp/neon-bridge/files.txt
```

- 기대 출력 (마지막 줄): `NB_PACK_OK id=<새 번호>` → S4.5 로 돌아간다.
- 이 되돌아가기는 한 작업에서 **3번까지**. 4번째면 멈추고 보고한다.

### S4.6b 자동 재요청

`재요청파일` 을 `retry_task=` 뒤의 경로로 바꾼다.

```bash
. /tmp/neon-bridge/env.sh; python3 "$NB_KIT/scripts/nb.py" pack --repo "$NB_REPO" --followup --task-file 재요청파일 --files-from /tmp/neon-bridge/files.txt
```

- 기대 출력 (마지막 줄): `NB_PACK_OK id=<새 번호>` → S4.5 로 돌아간다.
- 이 재요청은 한 작업에서 **2번까지**. 3번째면 멈추고 보고한다.

### S4.7 【사람 승인】 적용

S4.6 출력(바뀌는 파일 목록과 diff)을 사용자에게 보여 주고 묻는다.

> 위 변경을 저장소에 적용할까요? ("적용" 이라고 답하면 진행합니다.)

변경 내용이 작업과 맞는지는 네가 판단하지 않는다. 사용자가 본다. "적용" 이라는 답을 받은 뒤에만 실행한다. 다른 답이면 적용하지 않고 사용자의 다음 지시를 기다린다.

```bash
. /tmp/neon-bridge/env.sh; python3 "$NB_KIT/scripts/nb.py" apply
```

- 기대 출력 (마지막 줄): `NB_APPLY_OK id=<번호> changes=N`
- `NB_APPLY_STOP: SUSPICIOUS_REPLY` 이면 S4.6b 를, `NB_APPLY_NEED` 이면 S4.6a 를 따른다.

### S4.8 빌드/테스트

S4.1 의 답 3) 이 "없음" 이면 S4.10 으로 간다. 있으면 그 명령을 저장소에서 실행하고 출력을 파일로 남긴다. `명령` 두 글자만 사용자가 준 명령으로 바꾼다. 앞뒤의 괄호 `( )` 는 그대로 둔다.

```bash
. /tmp/neon-bridge/env.sh; cd "$NB_REPO" && ( 명령 ) > /tmp/neon-bridge/test.log 2>&1; echo "TEST_EXIT=$?"
```

- `TEST_EXIT=0` 이면: S4.10 으로 간다.
- 0 이 아니면: S4.9 로 간다.

### S4.9 실패 로그를 모델에게 돌려보내기

```bash
. /tmp/neon-bridge/env.sh; python3 "$NB_KIT/scripts/nb.py" pack --repo "$NB_REPO" --followup --task-file /tmp/neon-bridge/task.txt --log-file /tmp/neon-bridge/test.log --files-from /tmp/neon-bridge/files.txt
```

- 기대 출력 (마지막 줄): `NB_PACK_OK id=<새 번호>` → S4.5 로 돌아간다.
- 이 되돌아가기는 한 작업에서 **3번까지**. 4번째에도 `TEST_EXIT` 가 0 이 아니면 멈추고 보고한다. 되돌릴지는 사용자가 정한다.

### S4.10 작업 끝

사용자에게 알린다: 바뀐 파일 목록, 마지막 `TEST_EXIT` 값, 왕복 횟수. 커밋은 사용자가 한다.

방금 적용한 것을 되돌리라는 요청을 받으면:

```bash
. /tmp/neon-bridge/env.sh; python3 "$NB_KIT/scripts/nb.py" restore
```

- 기대 출력 (마지막 줄): `NB_RESTORE_OK id=<번호> files=N`
- 이 명령은 **가장 최근에 적용한 한 건**만 되돌린다. 더 앞의 것을 되돌리려면 사용자가 git 으로 한다.

다음 작업은 S4.1 부터 다시 한다. 서로 관계없는 새 작업이면 먼저 사용자에게 새 채팅을 열어 달라고 요청하고 S3.2 → S3.3 → S3.3a 를 다시 한다.

## 5. 수동 방식 (브라우저 자동 조작이 안 될 때)

`nb.py` 가 묶고 적용한다. 채팅에 붙여 넣고 답을 복사하는 것만 사용자가 한다.

### S5.1 왕복 시험 준비

```bash
. /tmp/neon-bridge/env.sh; python3 "$NB_KIT/scripts/nb.py" selftest --manual
```

- 기대 출력 (마지막 줄): `NB_SELFTEST_PACKED id=<번호>`. 그 위에 `prompt file : <경로>` 가 보인다.

### S5.2 【사람】 붙여넣기와 답 저장

사용자에게 그대로 요청한다. `<경로>` 는 S5.1 의 prompt file 경로다.

> 1) `<경로>` 파일의 내용 전체를 채팅에 붙여 넣고 보내 주세요. (또는 그 파일을 첨부하고 "첨부 파일의 지시를 그대로 따르세요" 라고 보내 주세요.)
> 2) 답이 끝나면 답 아래의 **복사** 버튼을 눌러 `/tmp/neon-bridge/reply.txt` 에 붙여 넣고 저장해 주세요.
> 다 되면 "저장함" 이라고 답해 주세요.

### S5.3 왕복 시험 확인

```bash
. /tmp/neon-bridge/env.sh; python3 "$NB_KIT/scripts/nb.py" selftest-verify --reply /tmp/neon-bridge/reply.txt
```

- 기대 출력 (마지막 줄): `NB_SELFTEST_OK ...`
- 다르면: 멈추고 보고한다.

### S5.4 작업 처리

4장을 그대로 따르되 S4.5 만 아래로 바꾼다.

- S4.4 의 출력에서 `prompt file : <경로>` 를 읽는다.
- S5.2 의 요청문을 그 경로로 다시 보여 주고 "저장함" 을 기다린다.
- S4.6 과 S4.7 의 명령 끝에 ` --reply /tmp/neon-bridge/reply.txt` 를 붙여 실행한다.

## 6. 끝났을 때 보고할 것

```bash
. /tmp/neon-bridge/env.sh; cat /tmp/neon-bridge/mock/status.log /tmp/neon-bridge/status.log 2>/dev/null
```

이 출력 전체를 사용자에게 준다. 명령별 마지막 상태 줄만 들어 있고 코드 내용은 없다. 함께 알릴 것:

- 어느 장까지 갔는가 (2장 리허설 / 3장 실제 연결 / 4장 작업).
- S3.4 의 결과가 입력창 방식에서 OK 였는가, 첨부 방식에서 OK 였는가, 둘 다 안 됐는가.
- 멈춘 단계가 있으면 그 단계 번호와 STOP 문구.

## 7. 정리

사용자가 정리를 요청하면:

```bash
rm -rf /tmp/neon-bridge
```

`/tmp/neon-bridge` 를 지우면 `restore` 로 되돌릴 수 없게 된다. 적용한 변경을 사용자가 확인한 뒤에만 지운다.

## 8. STOP 문구 표

`NB_<단계>_STOP:` 뒤의 첫 단어로 찾는다. 표에 없으면 멈추고 보고한다. 마지막 줄이 `NB_` 로 시작하지 않으면(오류 글자만 길게 나온 경우)도 멈추고 보고한다.

표에서 쓰는 두 명령:

```bash
. /tmp/neon-bridge/env.sh; python3 "$NB_KIT/scripts/nb.py" wait
```

```bash
. /tmp/neon-bridge/env.sh; python3 "$NB_KIT/scripts/nb.py" read
```

| STOP 문구 | 뜻 | 할 일 |
|---|---|---|
| `ORCA_CLI_NOT_FOUND` | Orca 터미널 밖에서 실행했다 | 사용자에게 "Orca 안의 터미널에서 실행해야 합니다" 라고 알리고 멈춘다. |
| `ORCA_ERROR ... browser_no_tab` / `browser_tab_not_found` | 채팅 탭이 닫혔다 | S3.1 부터 다시 한다. |
| `ORCA_ERROR ... browser_stale_ref` | 화면이 바뀌는 중이었다 | 같은 명령을 한 번만 다시 실행한다. `send`, `ask` 는 다시 실행하지 않는다 (아래 `ALREADY_SENT` 참고). |
| `ORCA_ERROR` (그 밖) / `ORCA_TIMEOUT` / `ORCA_BAD_OUTPUT` | Orca 명령 실패 | 멈추고 보고한다. |
| `NOT_SET_UP` / `NO_PAGE` | 3장을 건너뛰었다 | S3.2 부터 한다. |
| `ELEMENT_NOT_UNIQUE` | 입력창·버튼을 못 찾았다 (화면이 바뀜, 로그인 풀림) | 사용자에게 채팅 탭 상태를 확인해 달라고 요청하고 S3.3 을 다시 한다. 또 나오면 멈춘다. |
| `ALREADY_SENT` | 이 요청은 이미 보냈다 | 다시 보내지 않는다. 아래 "기다리기" 명령을 실행하고, `NB_WAIT_OK` 면 "읽기" 명령을 실행한 뒤 S4.6 으로 간다. `wait` 가 STOP 이면 멈추고 보고한다. |
| `NOT_SUBMITTED` | 프롬프트를 넣었지만 보내기가 안 됐다 (입력창에 그대로 남아 있다) | 다시 `send`/`ask` 하지 않는다. 사용자에게 "채팅 탭에서 보내기 버튼을 직접 눌러 주세요" 라고 요청하고 "눌렀음" 을 받은 뒤, 아래 "기다리기" → "읽기" 명령을 실행하고 원래 하던 단계의 다음으로 간다. (`selftest` 중이었다면 "읽기" 뒤에 `selftest-verify` 를 실행한다: `. /tmp/neon-bridge/env.sh; python3 "$NB_KIT/scripts/nb.py" selftest-verify`) 그리고 보고에 이 일을 적는다. |
| `MARKER_ALREADY_ON_PAGE` | 같은 번호의 답이 이미 화면에 있다 | 아래 "읽기" 명령을 실행하고 S4.6 으로 간다. |
| `INPUT_NOT_UNIQUE` | 입력창 후보가 여럿이거나 없다 | S3.3 의 설명을 따른다. |
| `NO_BROWSER_TAB` | Orca 브라우저 탭이 하나도 없다 | S3.1 부터 다시 한다. |
| `NEED_REFUSED` | 모델이 git 이 관리하지 않는 파일만 요청했다 | 보내지 않는다. 사용자에게 알리고 멈춘다. |
| `WRITE_FAILED` / `IO_ERROR` | 파일을 쓰다 실패했다 (쓴 것은 원래대로 돌려놓았다) | 멈추고 보고한다. |
| `RESTORE_OUT_OF_ORDER` | 가장 최근 적용이 아닌 것을 되돌리려 했다 | `--id` 없이 `restore` 를 실행한다. |
| `NO_TASK` / `REPO_NOT_FOUND` / `BAD_ID` / `TREE_FAILED` / `PYTHON_TOO_OLD` | 명령에 준 값이 틀렸거나 환경이 맞지 않다 | 멈추고 보고한다. |
| `NO_DONE_MARKER` | 답이 중간에 끊겼거나 모델이 형식을 안 지켰다 | 사용자에게 채팅 화면을 봐 달라고 요청하고 멈춘다. (오류 표시, 사용량 한도, 로그인 풀림일 수 있다.) |
| `WAIT_TIMEOUT` | 20분 안에 답이 안 끝났다 | 멈추고 보고한다. |
| `REPLY_NOT_FOUND` / `PAGE_READ_FAILED` | 화면에서 답을 못 읽었다 | 멈추고 보고한다. 사용자가 원하면 5장으로 간다. |
| `INCOMPLETE_REPLY` | 답에 끝 표시가 없다 | 수동 방식이면 사용자에게 답 전체를 다시 복사해 달라고 한다. 자동 방식이면 멈추고 보고한다. |
| `BAD_REPLY` / `EMPTY_REPLY` | 모델이 형식을 어겼다 | 사용자에게 알리고 멈춘다. |
| `SUSPICIOUS_REPLY ... retry_task=` | 답이 잘렸거나 FIND 가 안 맞는다 | S4.6b 를 따른다. |
| `BAD_PATH` | 답이 저장소 밖 경로를 쓰려 했다 | 적용하지 않는다. 멈추고 보고한다. |
| `TOO_BIG` | 묶음이 30만 자를 넘는다 | 사용자에게 파일 수를 줄여 달라고 요청하고 S4.1 로 간다. |
| `FILE_NOT_FOUND` / `BINARY_FILE` / `NOT_UTF8` / `MARKER_IN_SOURCE` | 보낼 수 없는 파일이 목록에 있다 | 문구에 나온 파일 이름을 사용자에게 알리고 목록을 고쳐 달라고 요청한다. |
| `ALREADY_APPLIED` | 이 답은 이미 적용했다 | 다시 적용하지 않는다. S4.8 로 간다. |
| `NO_ID` / `UNKNOWN_ID` / `NO_REPLY_FILE` / `NO_BACKUP` | 앞 단계를 건너뛰었다 | 건너뛴 단계로 돌아간다. 어느 단계인지 모르면 멈추고 보고한다. |
| `MODEL_CHANGED` | 채팅 화면의 모델이 지정한 것과 달라졌다 | S3.3a 의 `model` 명령을 다시 실행한 뒤, STOP 이 났던 명령을 다시 실행한다. |
| `MODEL_MENU_NOT_FOUND` / `MODEL_NOT_FOUND` | 모델 선택 버튼이나 항목을 못 찾았다 | S3.3a 의 표를 따른다. |
| `SELFTEST_MISMATCH` | 글자가 왕복 중에 바뀐다 | S3.5 를 따른다. |
| `SELFTEST_FILE_MISSING` | 모델이 시험 파일을 안 돌려줬다 | `selftest` 를 한 번만 다시 실행한다. 또 나오면 멈춘다. |
