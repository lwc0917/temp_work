# 실행 지침서 — neon-proxy (채팅 전용 모델을 코딩 에이전트의 모델로 쓰기)

> 한 줄 요약: 이 문서의 단계를 위에서부터 그대로 실행한다. 각 명령의 **마지막 줄**이 `NP_..._OK`(또는 `NB_..._OK`) 이면 다음 단계로 가고, `..._STOP:` 이면 9장의 표에서 그 문구를 찾아 적힌 대로만 한다.

| 장 | 하는 일 | 사람이 필요한가 |
|---|---|---|
| 1 | 준비와 오프라인 점검 | 값 2개 받기 |
| 2 | 연습용 채팅 페이지로 리허설 | 아니오 |
| 3 | 길 A: 공식 API 로 연결 시험 | ID 3개 받기 |
| 4 | 길 B: 브라우저 채팅 화면으로 연결 시험 | 로그인 확인 |
| 5 | 실제 작업 한 건 (내장 소형 에이전트) | 작업 내용, 결과 승인 |
| 6 | OpenCode 연결 (설치돼 있을 때만) | 작업 내용, 결과 승인 |
| 7 | 보고 | 아니오 |
| 8 | 정리 | 아니오 |

3장과 4장은 **둘 다** 시험한다. 둘 다 되면 A 를 쓴다. 하나만 되면 그것을 쓴다.

## 0. 네가 할 일과 하지 않을 일

할 일: 단계를 순서대로 실행하고, 실제 출력의 마지막 줄을 "기대 출력"과 비교한다.

하지 않을 일. 하나라도 하게 되면 그 자리에서 멈춘다.

- 제품 저장소의 코드·테스트·설정을 네가 직접 고치지 않는다. 파일은 5장의 `mini_agent.py` 나 6장의 OpenCode 가 고친다.
- `np.py`, `mini_agent.py`, `nb.py` 와 키트 폴더의 파일을 고치지 않는다.
- 채팅 페이지에 직접 글자를 입력하지 않는다.
- 로그인, 인증, 모델 선택, 토큰 발급을 대신 하지 않는다. 사용자에게 요청한다.
- 토큰이나 비밀번호를 화면에 출력하거나 보고에 넣지 않는다.
- `git commit`, `git push`, `git reset`, `git checkout`, `git clean`, `git stash` 를 실행하지 않는다.
- 키트 폴더의 파일을 제품 저장소 안으로 복사하지 않는다.
- 기대 출력과 다를 때 원인을 조사하거나 다른 방법을 시도하지 않는다. 9장의 표에 없으면 멈추고 보고한다.
- `/tmp/neon-proxy` 안의 파일 내용을 외부 사이트에 올리지 않는다.

멈출 때 보고 형식: `단계 번호 / 실행한 명령 / 출력의 마지막 10줄`.

용어 네 개만 기억한다.

- **키트**: 이 문서가 들어 있는 폴더(`neon-proxy`). 바로 옆에 `neon-bridge` 폴더가 있어야 한다.
- **작업 폴더**: `/tmp/neon-proxy` 로 고정한다.
- **변환 서버**: `np.py serve`. 에이전트의 요청을 채팅 모델로 전달하고 답을 돌려준다.
- **길 A / 길 B**: 채팅 모델에 닿는 두 방법. A 는 공식 API, B 는 Orca 내장 브라우저의 채팅 화면.

알아 둘 것 하나: 5장과 6장에서 에이전트가 읽는 **파일 내용과 명령 출력은 전부 채팅 서비스로 전송된다.** 사용자가 정한 제품 저장소 밖의 것을 읽히지 않는다.

## 1. 준비

### S1.1 【질문】 값 2개 받기

사용자에게 아래를 그대로 묻고 답을 받는다.

> 1) 키트 폴더(neon-proxy)의 절대 경로를 알려 주세요. (이 RUNBOOK.md 가 들어 있는 폴더)
> 2) 작업할 제품 저장소의 절대 경로를 알려 주세요.

### S1.2 환경 파일 만들기

아래 명령에서 `KIT경로` 와 `REPO경로` 두 군데만 S1.1 의 답으로 바꿔서 실행한다.

```bash
umask 077; mkdir -p /tmp/neon-proxy && chmod 700 /tmp/neon-proxy && printf 'export NP_KIT="%s"\nexport NP_REPO="%s"\nexport NP_WORK=/tmp/neon-proxy\n' "KIT경로" "REPO경로" > /tmp/neon-proxy/env.sh && . /tmp/neon-proxy/env.sh && printf 'export NB_KIT="%s"\n' "$(cd "$NP_KIT/../neon-bridge" && pwd)" >> /tmp/neon-proxy/env.sh && . /tmp/neon-proxy/env.sh && ls "$NP_KIT/scripts/np.py" "$NB_KIT/scripts/nb.py" "$NP_REPO/.git" > /dev/null && echo ENV_OK
```

- 기대 출력: `ENV_OK`
- 다르면: 경로가 틀렸거나 `neon-bridge` 폴더가 키트 옆에 없다. S1.1 로 돌아가 다시 묻는다.

이후 모든 명령은 `. /tmp/neon-proxy/env.sh;` 로 시작한다. 빼먹지 않는다.

### S1.3 오프라인 점검

```bash
. /tmp/neon-proxy/env.sh; python3 "$NP_KIT/tests/test_np.py" 2>&1 | tail -1
```

- 기대 출력: `OK`
- 다르면: 멈추고 보고한다.

### S1.4 도구 점검

```bash
. /tmp/neon-proxy/env.sh; python3 "$NP_KIT/scripts/np.py" doctor
```

- 기대 출력: 마지막 줄이 `NP_DOCTOR_OK browser=... gcloud=... token_env=... api_config=...`
- 이 줄을 그대로 적어 둔다. 3장과 4장에서 쓴다.
- `NP_DOCTOR_STOP:` 이면 9장.

## 2. 연습용 채팅 페이지 리허설

실제 모델을 쓰지 않고, 브라우저 조작과 도구 호출 왕복이 이 PC 에서 되는지 본다. S1.4 에서 `browser=no` 였으면 이 장과 4장을 건너뛰고 3장으로 간다.

### S2.1 연습용 페이지 열기

```bash
. /tmp/neon-proxy/env.sh; NB_PROFILE=/tmp/neon-proxy/mock-profile.json NB_WORK=/tmp/neon-proxy/mock python3 "$NB_KIT/scripts/nb.py" start --url "file://$NB_KIT/tests/mock_chat.html?shadow=1"
```

- 기대 출력: 마지막 줄이 `NB_START_OK page=<페이지id> mode=type model=...`
- `page=` 뒤의 값을 적어 둔다 (이하 `연습페이지id`).
- 다르면: 9장.

### S2.2 도구 호출 왕복 시험

```bash
. /tmp/neon-proxy/env.sh; NB_PROFILE=/tmp/neon-proxy/mock-profile.json NP_WORK=/tmp/neon-proxy/mock python3 "$NP_KIT/scripts/np.py" selftest --backend browser --quick
```

- 기대 출력: 마지막 줄이 `NP_SELFTEST_OK steps=1 (quick)`
- 20초쯤 걸린다.
- 다르면: 9장. 여기서 실패하면 4장도 실패하므로 4장은 건너뛴다.

### S2.3 연습용 탭 닫기

`연습페이지id` 를 S2.1 의 값으로 바꾼다.

```bash
. /tmp/neon-proxy/env.sh; "${ORCA_CLI_COMMAND:-orca-ide}" tab close --page 연습페이지id --json
```

- 기대 출력: 여러 줄이 나온다. 마지막 줄이 아니라 출력 어딘가에 `"ok": true` 가 있으면 된다.
- 다르면: 무시하고 다음으로 간다.

## 3. 길 A — 공식 API (StreamAssist)

Gemini Enterprise 채팅과 같은 비서를 API 로 부른다. 필요한 것: 접근 토큰, 프로젝트 ID, 위치, 앱 ID.

### S3.1 토큰 수단 확인

S1.4 의 줄을 본다.

- `gcloud=yes` 또는 `token_env=yes` → S3.2 로 간다.
- 둘 다 `no` → 사용자에게 아래를 그대로 전하고 답을 기다린다.

> 길 A 에는 Google Cloud 접근 토큰이 필요합니다. 이 PC 에 gcloud 가 없습니다.
> 다른 곳에서 `gcloud auth print-access-token` 으로 받은 토큰이 있으면, 직접 `/tmp/neon-proxy/env.sh` 맨 아래에 `export NP_TOKEN=토큰값` 한 줄을 추가하고 "추가함" 이라고 답해 주세요. (토큰은 1시간쯤 유효합니다. 저에게 토큰 값을 보여 주지 마세요.)
> 없으면 "없음" 이라고 답해 주세요.

"없음" 이면 이 장을 끝내고 4장으로 간다. 보고에 `길 A: 토큰 수단 없음` 이라고 적는다.

### S3.2 ID 찾기

S1.4 에서 `browser=no` 였으면 이 단계를 건너뛰고 S3.3 의 질문으로 간다.

【사람】 먼저 사용자에게 요청한다: "Orca 내장 브라우저의 Gemini Enterprise 채팅 탭에서 아무 질문이나 하나 보내 주세요. 보냈으면 '보냄' 이라고 답해 주세요."

답을 받은 뒤:

```bash
. /tmp/neon-proxy/env.sh; python3 "$NP_KIT/scripts/np.py" api-ids
```

- 기대 출력: `project=... location=... collection=... engine=... (seen N times)` 줄이 하나 이상, 마지막 줄 `NP_IDS_OK found=N`
- `NP_IDS_STOP: IDS_NOT_FOUND` 이면: 오류가 아니다. S3.3 에서 사용자에게 묻는다.

### S3.3 【질문】 ID 와 모델 이름 확정

S3.2 에서 찾은 줄이 있으면 그 줄들을 보여 주며 묻는다. 없으면 값을 직접 묻는다.

> 1) 프로젝트 ID, 위치(global / us / eu), 앱 ID(engine) 를 확정해 주세요. [찾은 줄이 있으면 여기에 붙인다]
> 2) Neon 의 모델 ID(Vertex AI 모델 이름)를 아시면 알려 주세요. 여러 개여도 됩니다. 모르면 "모름" 이라고 답해 주세요.

사용자가 ID 를 모른다고 하면 이 장을 끝내고 4장으로 간다. 보고에 `길 A: ID 모름` 이라고 적는다.

### S3.4 API 시험

`프로젝트`, `위치`, `앱ID` 를 S3.3 의 답으로 바꾼다. 모델 ID 를 받았으면 하나마다 `--model 모델ID` 를 뒤에 붙인다. "모름" 이면 `--model` 을 붙이지 않는다.

```bash
. /tmp/neon-proxy/env.sh; python3 "$NP_KIT/scripts/np.py" api-probe --project 프로젝트 --location 위치 --engine 앱ID
```

- 1~3분 걸린다.
- 기대 출력: `P1` ~ `P6` 줄이 나오고 마지막 줄이 `NP_PROBE_OK basic=yes session=... model=... large=... format=...`
- 이 마지막 줄을 그대로 적어 둔다.
- `NP_PROBE_STOP:` 이면 9장.

### S3.5 시험 결과 읽기

S3.4 의 마지막 줄에서 값 네 개를 읽고, 아래 표를 **위에서부터** 본다. 처음 맞는 줄 하나만 따른다.

| 조건 | 할 일 |
|---|---|
| `format=no` | 길 A 를 쓰지 않는다. 보고에 `길 A: format=no` 라고 적고 4장으로 간다. |
| `large=no` | 길 A 를 쓰지 않는다. 보고에 `길 A: large=no` 라고 적고 4장으로 간다. |
| `model=rejected` | 사용자에게 "API 가 지정한 모델 ID 를 받지 않았습니다. 기본 모델로 계속할까요?" 라고 묻는다. "예" 면 다음 줄로, "아니오" 면 4장으로 간다. |
| `session=no` | `echo 'export NP_HISTORY=full' >> /tmp/neon-proxy/env.sh` 를 실행하고 S3.6 으로 간다. |
| 그 밖 | S3.6 으로 간다. |

`model=not-tested` 는 모델 ID 를 주지 않았다는 뜻이다. 어떤 모델이 답하는지는 관리자가 정한 기본값에 달렸다. 보고에 그대로 적는다.

### S3.6 길 A 로 도구 호출 왕복 시험

```bash
. /tmp/neon-proxy/env.sh; python3 "$NP_KIT/scripts/np.py" selftest --backend api --history "${NP_HISTORY:-delta}"
```

- 기대 출력: 마지막 줄이 `NP_SELFTEST_OK steps=2`
- OK 이면 아래를 실행한다.

```bash
echo 'export NP_BACKEND=api' >> /tmp/neon-proxy/env.sh; echo SAVED
```

- `NP_SELFTEST_STOP:` 이면 9장. 보고에 `길 A: selftest 실패` 와 STOP 문구를 적고 4장으로 간다.

길 A 가 됐어도 4장을 한다. 4장의 결과는 보고에만 쓴다.

## 4. 길 B — Orca 내장 브라우저의 채팅 화면

S1.4 에서 `browser=no` 였거나 S2.2 가 실패했으면 이 장을 건너뛴다.

### S4.1 【질문】 채팅 탭 확인과 주소 받기

> 1) Orca 내장 브라우저에서 Gemini Enterprise 에 로그인돼 있는지 확인해 주세요.
> 2) Gemini Enterprise 의 **새 채팅** 화면 주소를 알려 주세요. (새 채팅 버튼을 누른 직후 주소창의 값)

### S4.2 채팅 탭 준비

neon-bridge 에서 저장해 둔 설정(입력 방식, 모델)을 그대로 쓴다. `새채팅주소` 를 S4.1 의 답으로 바꾼다.

```bash
. /tmp/neon-proxy/env.sh; NB_WORK=/tmp/neon-bridge python3 "$NB_KIT/scripts/nb.py" start --url "새채팅주소"
```

- 기대 출력: 마지막 줄이 `NB_START_OK page=... mode=... model=...`
- 이 줄을 적어 둔다.
- `model=(not set; using the page default)` 이면 사용자에게 알린다: "모델이 지정돼 있지 않아 화면의 기본 모델로 갑니다. Neon 으로 고정하려면 neon-bridge RUNBOOK 의 S3.3a 를 먼저 하세요." 사용자가 "계속" 이라고 하면 진행한다.
- `mode=type` 인데 사용자가 전에 첨부 방식으로 맞춰 두었다고 하면: neon-bridge 설정이 이 PC 에 남아 있지 않은 것이다. 사용자에게 "neon-bridge RUNBOOK 3장(S3.1~S3.5)을 먼저 끝내야 합니다" 라고 알리고 이 장을 끝낸다.
- 그 밖의 STOP 은 9장.

### S4.3 길 B 로 도구 호출 왕복 시험 (짧게)

```bash
. /tmp/neon-proxy/env.sh; python3 "$NP_KIT/scripts/np.py" selftest --backend browser --quick --history "${NP_HISTORY:-delta}"
```

- 기대 출력: 마지막 줄이 `NP_SELFTEST_OK steps=1 (quick)`
- 다르면 9장. 표에서 "길 B 를 쓰지 않는다" 로 끝나면 5장으로 간다.

### S4.4 길 B 로 도구 호출 왕복 시험 (전체)

```bash
. /tmp/neon-proxy/env.sh; python3 "$NP_KIT/scripts/np.py" selftest --backend browser --history "${NP_HISTORY:-delta}"
```

- 기대 출력: 마지막 줄이 `NP_SELFTEST_OK steps=2`
- OK 이고 `/tmp/neon-proxy/env.sh` 에 `NP_BACKEND` 줄이 아직 없으면 아래를 실행한다. (이미 있으면 길 A 를 쓰는 것이므로 실행하지 않는다.)

```bash
grep -q NP_BACKEND /tmp/neon-proxy/env.sh || echo 'export NP_BACKEND=browser' >> /tmp/neon-proxy/env.sh; grep NP_BACKEND /tmp/neon-proxy/env.sh
```

- `NP_SELFTEST_STOP: SELFTEST_AGENT_FAILED ...` 안에 `NO_DONE_MARKER`, `WRONG_ID_REPLY`, `ELEMENT_NOT_UNIQUE` 중 하나가 있고 그것이 **두 번째 요청부터** 나오면: 같은 채팅에 이어 보내기가 안 되는 것이다. 아래를 실행하고 S4.4 를 한 번만 다시 한다.

```bash
echo 'export NP_HISTORY=full' >> /tmp/neon-proxy/env.sh; echo SAVED
```

## 5. 실제 작업 한 건 — 내장 소형 에이전트

`/tmp/neon-proxy/env.sh` 에 `NP_BACKEND` 줄이 없으면(3장과 4장이 모두 안 됨) 이 장과 6장을 건너뛰고 7장으로 간다.

### S5.1 【질문】 작업 내용 받기

> 1) 모델에게 시킬 작업을 알려 주세요. (무엇을, 어느 파일 근처에서, 끝났다고 볼 기준)
> 2) 모델이 저장소 안에서 셸 명령(빌드·테스트)을 실행해도 됩니까? (예/아니오)
> 참고: 모델이 읽는 파일 내용과 명령 출력은 채팅 서비스로 전송됩니다.

### S5.2 저장소 상태 확인

```bash
. /tmp/neon-proxy/env.sh; git -C "$NP_REPO" status --short | wc -l
```

- 기대 출력: `0`
- 0 이 아니면: 사용자에게 "저장소에 커밋되지 않은 변경이 있습니다. 모델의 변경과 섞이면 되돌리기 어렵습니다. 계속할까요?" 라고 묻고, "예" 일 때만 진행한다.

### S5.3 작업 내용 저장

네 파일 쓰기 도구로 `/tmp/neon-proxy/task.txt` 를 만든다. 내용은 S5.1 의 1) 답을 그대로 적는다. 요약하거나 고치지 않는다.

```bash
wc -c /tmp/neon-proxy/task.txt
```

- 기대 출력: 0 보다 큰 숫자.

### S5.4 변환 서버 켜기

```bash
. /tmp/neon-proxy/env.sh; nohup python3 "$NP_KIT/scripts/np.py" serve --backend "$NP_BACKEND" --history "${NP_HISTORY:-delta}" > /tmp/neon-proxy/serve.log 2>&1 & sleep 4; tail -1 /tmp/neon-proxy/serve.log
```

- 기대 출력: `NP_SERVE_OK listening on http://127.0.0.1:8787/v1 (model name: neon)`
- `NP_SERVE_STOP: PORT_IN_USE` 이면: 이미 켜져 있다. S5.7 의 끄기 명령을 실행하고 이 단계를 한 번 다시 한다.

### S5.5 작업 실행

S5.1 의 2) 답이 "예" 면 명령 끝에 ` --allow-run` 을 붙인다. "아니오" 면 붙이지 않는다.

```bash
. /tmp/neon-proxy/env.sh; python3 "$NP_KIT/scripts/mini_agent.py" --repo "$NP_REPO" --task-file /tmp/neon-proxy/task.txt
```

- 길 B 는 한 단계에 10초~수 분이 걸린다. 끝날 때까지 기다린다. 중간에 다시 실행하지 않는다.
- 기대 출력: `=== final answer ===` 아래에 모델의 답이 나오고 마지막 줄이 `NP_AGENT_OK`
- `NP_AGENT_STOP:` 이면 9장.

### S5.6 【사람 승인】 결과 확인

```bash
. /tmp/neon-proxy/env.sh; git -C "$NP_REPO" status --short; git -C "$NP_REPO" diff --stat | tail -5
```

이 출력과 S5.5 의 `=== final answer ===` 부분을 사용자에게 보여 주고 묻는다.

> 모델이 위와 같이 바꿨습니다. 그대로 둘까요? 되돌리려면 직접 `git checkout -- .` (새로 생긴 파일은 `git clean -fd`) 를 실행해 주세요.

너는 되돌리기 명령을 실행하지 않는다.

### S5.7 변환 서버 끄기

```bash
kill "$(cat /tmp/neon-proxy/serve.pid)" 2>/dev/null; sleep 1; echo SERVER_STOPPED
```

- 기대 출력: `SERVER_STOPPED`

## 6. OpenCode 연결 (설치돼 있을 때만)

### S6.1 OpenCode 가 있는지 확인

```bash
command -v opencode && opencode --version
```

- 아무것도 안 나오면: OpenCode 가 없다. 이 장을 건너뛰고 7장으로 간다. 보고에 `OpenCode 없음` 이라고 적는다.
- 버전이 `1.` 으로 시작하면 `설정파일` 은 `opencode.v1.json`, 그 밖이면 `opencode.v2.json` 이다.

### S6.2 설정 파일 복사

`설정파일` 을 S6.1 에서 정한 이름으로 바꾼다.

```bash
. /tmp/neon-proxy/env.sh; cp "$NP_KIT/examples/설정파일" /tmp/neon-proxy/opencode.json && echo COPIED
```

- 기대 출력: `COPIED`

### S6.3 【질문】 작업 내용 받기

S5.1 과 같은 질문을 한다. OpenCode 는 셸 명령을 실행하므로 2) 가 "아니오" 면 이 장을 건너뛴다. 덧붙여 알린다.

> OpenCode 는 저장소의 AGENTS.md / CLAUDE.md 와 홈 폴더의 같은 이름 파일을 읽어 모델에게 함께 보냅니다.

### S6.4 변환 서버 켜기

S5.4 를 그대로 한다.

### S6.5 작업 실행

`작업내용` 을 S6.3 의 답으로 바꾼다. 큰따옴표가 들어 있으면 작은따옴표로 바꿔 적는다.

```bash
. /tmp/neon-proxy/env.sh; cd "$NP_REPO" && OPENCODE_CONFIG=/tmp/neon-proxy/opencode.json opencode run --model neon/neon "작업내용" < /dev/null 2>&1 | tail -40
```

- 끝날 때까지 기다린다. `< /dev/null` 을 빼면 끝나지 않는다.
- 기대 출력: 도구 사용 줄(`→ Read ...`, `← Edit ...`)과 모델의 마지막 답. `Error:` 로 시작하는 줄이 없다.
- `Error:` 줄이 있으면 9장에서 그 뒤의 첫 단어로 찾는다. 표에 없으면 멈추고 보고한다.

### S6.6 결과 확인과 서버 끄기

S5.6, S5.7 을 그대로 한다.

## 7. 끝났을 때 보고할 것

```bash
cat /tmp/neon-proxy/mock/status.log /tmp/neon-proxy/status.log 2>/dev/null; grep "^\[" /tmp/neon-proxy/serve.log 2>/dev/null | tail -30
```

이 출력 전체를 사용자에게 준다. 명령별 상태 줄과 요청별 크기·시간만 들어 있고 코드 내용은 없다. 함께 알릴 것:

- S1.4 의 `NP_DOCTOR_OK` 줄.
- 길 A: S3.4 의 `NP_PROBE_OK` 줄(또는 STOP 문구)과 S3.6 의 결과.
- 길 B: S4.2 의 `NB_START_OK` 줄, S4.3 과 S4.4 의 결과.
- 최종으로 쓴 길(`NP_BACKEND` 값)과 `NP_HISTORY` 값.
- 5장·6장: 한 요청에 걸린 시간(`reply after N s`), `PROBLEM:` 이 붙은 줄의 수.
- 멈춘 단계가 있으면 그 단계 번호와 STOP 문구.

## 8. 정리

사용자가 정리를 요청하면:

```bash
kill "$(cat /tmp/neon-proxy/serve.pid 2>/dev/null)" 2>/dev/null; rm -rf /tmp/neon-proxy
```

`/tmp/neon-proxy/turns` 에는 모델에게 보낸 글과 받은 답(코드 포함)이 그대로 남아 있다. 필요 없으면 지운다.

## 9. STOP 문구 표

`..._STOP:` 뒤의 첫 단어로 찾는다. 표에 없으면 멈추고 보고한다. 마지막 줄이 `NP_` 나 `NB_` 로 시작하지 않으면(오류 글자만 길게 나온 경우)도 멈추고 보고한다.

`NB_` 로 시작하는 STOP 중 이 표에 없는 것은 neon-bridge RUNBOOK 8장의 표에서 찾는다.

| STOP 문구 | 뜻 | 할 일 |
|---|---|---|
| `NB_NOT_FOUND` | 키트 옆에 `neon-bridge` 폴더가 없다 | 사용자에게 "neon-proxy 와 neon-bridge 폴더를 같은 위치에 두어야 합니다" 라고 알리고 멈춘다. |
| `PYTHON_TOO_OLD` | Python 3.8 미만 | 멈추고 보고한다. |
| `ORCA_CLI_NOT_FOUND` | Orca 터미널 밖에서 실행했다 | 사용자에게 "Orca 안의 터미널에서 실행해야 합니다" 라고 알린다. 길 B 는 쓰지 않는다. |
| `LOGIN_NEEDED` | 채팅 화면에 입력창이 없다 (로그인 풀림, 화면이 늦게 뜸) | 사용자에게 "Orca 내장 브라우저의 채팅 탭에서 로그인 상태를 확인해 주세요" 라고 요청하고, 답을 받은 뒤 같은 명령을 한 번만 다시 실행한다. 또 나오면 멈춘다. |
| `MODEL_CHANGED` / `MODEL_MENU_UNKNOWN` | 화면의 모델이 저장한 것과 다르다 | 사용자에게 알리고 neon-bridge RUNBOOK S3.3a 를 다시 하게 한다. 멈춘다. |
| `ELEMENT_NOT_UNIQUE` / `INPUT_NOT_UNIQUE` | 입력창·버튼을 못 찾았다 | 첫 요청(`[001]`)에서 나왔으면: 같은 명령을 한 번만 다시 실행하고, 또 나오면 길 B 를 쓰지 않는다. 두 번째 요청부터 나왔으면: `echo 'export NP_HISTORY=full' >> /tmp/neon-proxy/env.sh` 를 실행하고 같은 명령을 한 번만 다시 실행한다. 또 나오면 STOP 줄 전체를 보고에 적고 길 B 를 쓰지 않는다. |
| `NOT_SUBMITTED` | 글을 넣었지만 보내기가 안 됐다 | 같은 명령을 한 번만 다시 실행한다. 또 나오면 길 B 를 쓰지 않는다. 보고에 적는다. |
| `ORCA_ERROR` / `ORCA_TIMEOUT` / `ORCA_BAD_OUTPUT` / `PAGE_READ_FAILED` | Orca 브라우저 명령 실패 | 같은 명령을 한 번만 다시 실행한다. 또 나오면 멈추고 보고한다. |
| `WRONG_ID_REPLY` | 모델이 글의 끝을 못 봤다 (화면이 긴 글을 잘랐다) | 길 B 가 "입력 방식(mode=type)" 이면 사용자에게 "neon-bridge RUNBOOK S3.5 로 첨부 방식으로 바꿔야 합니다" 라고 알리고 멈춘다. 이미 첨부 방식(mode=attach)이면 멈추고 보고한다. |
| `NO_DONE_MARKER` | 모델이 형식을 지키지 않았거나 답이 끊겼다 | 같은 명령을 한 번만 다시 실행한다. 또 나오면 그 길을 쓰지 않는다. 보고에 적는다. |
| `WAIT_TIMEOUT` | 답이 20분 안에 끝나지 않았다 | 멈추고 보고한다. |
| `MARKER_ALREADY_ON_PAGE` | 같은 번호의 답이 화면에 있다 | 같은 명령을 한 번만 다시 실행한다. |
| `TOKEN_FAILED` | 토큰을 못 받았다 | 사용자에게 "터미널에서 `gcloud auth login` 을 직접 실행해 주세요" 라고 요청하고, 답을 받은 뒤 같은 명령을 한 번만 다시 실행한다. |
| `API_NOT_CONFIGURED` | S3.4 를 건너뛰었다 | S3.2 부터 한다. |
| `API_HTTP_401` | 토큰이 만료됐거나 거부됐다 | `TOKEN_FAILED` 와 같이 한다. `NP_TOKEN` 을 쓰는 중이면 사용자에게 새 토큰으로 `env.sh` 를 고쳐 달라고 요청한다. |
| `API_HTTP_403` | 이 계정에 API 호출 권한이 없거나 API 가 꺼져 있다 | 길 A 를 쓰지 않는다. 보고에 STOP 줄 전체를 적고 4장으로 간다. |
| `API_HTTP_404` | 프로젝트·위치·앱 ID 중 하나가 틀렸다 | S3.3 으로 돌아가 한 번만 다시 묻는다. 또 나오면 길 A 를 쓰지 않는다. |
| `API_HTTP_400` | 요청을 받아 주지 않았다 | 멈추지 않는다. 보고에 STOP 줄 전체를 적고 길 A 를 쓰지 않는다. 4장으로 간다. |
| `API_HTTP_429` | 호출 한도를 넘었다 | 5분 뒤 같은 명령을 한 번만 다시 실행한다. 또 나오면 길 A 를 쓰지 않는다. |
| `API_HTTP_5..` / `API_UNREACHABLE` / `API_BAD_JSON` | 서버 오류이거나 망에서 막혔다 | 같은 명령을 한 번만 다시 실행한다. 또 나오면 길 A 를 쓰지 않는다. 보고에 적는다. |
| `API_EMPTY_ANSWER` / `API_ERROR` | 답이 비었다 (정책으로 막힘, 응답 형식이 문서와 다름) | 길 A 를 쓰지 않는다. 보고에 STOP 줄 전체를 적는다. `/tmp/neon-proxy/probe-last-reply.json` 은 이 PC 에 둔 채 사용자에게 경로만 알린다. |
| `API_ATTACH_FAILED` | 긴 글을 파일로 올리지 못했다 | 길 A 를 쓰지 않는다. 보고에 적는다. |
| `IDS_NOT_FOUND` | 탭에서 ID 를 못 찾았다 | 오류가 아니다. S3.3 에서 사용자에게 묻는다. |
| `SELFTEST_READ_FAILED` | 도구 호출은 됐지만 모델의 답이 기대와 다르다 | 같은 명령을 한 번만 다시 실행한다. 또 나오면 그 길을 쓰지 않는다. |
| `SELFTEST_WRITE_FAILED` | 모델이 쓴 파일이 글자 단위로 다르다 | 같은 명령을 한 번만 다시 실행한다. 또 나오면 보고에 STOP 줄 전체를 적고, 사용자에게 "코드를 그대로 옮기지 못합니다. 이 길은 권하지 않습니다" 라고 알린다. |
| `SELFTEST_AGENT_FAILED` | 왕복 도중 실패 | 문구 안에 이 표의 다른 단어(`NO_DONE_MARKER`, `WRONG_ID_REPLY`, `API_HTTP_...` 등)가 있으면 그 줄을 따른다. 없으면 멈추고 보고한다. |
| `PORT_IN_USE` | 8787 포트를 다른 프로그램이 쓰고 있다 | S5.7 의 끄기 명령을 실행하고 한 번 다시 한다. 또 나오면 멈추고 보고한다. |
| `NP_AGENT_STOP: the model did not follow the reply format` | 모델이 형식을 세 번 연속 지키지 않았다 | S5.5 를 한 번만 다시 실행한다. 또 나오면 멈추고 보고한다. |
| `NP_AGENT_STOP:` 뒤에 이 표의 다른 단어(`WRONG_ID_REPLY`, `NO_DONE_MARKER`, `LOGIN_NEEDED`, `API_HTTP_...` 등) | 채팅에 닿지 못했다 | 그 단어의 줄을 따른다. "같은 명령을 다시" 는 S5.5 를 뜻한다. |
| `NP_AGENT_STOP: cannot reach` | 변환 서버가 꺼져 있다 | S5.4 를 하고 S5.5 를 한 번만 다시 한다. 또 나오면 `tail -5 /tmp/neon-proxy/serve.log` 의 출력과 함께 멈추고 보고한다. |
| `NP_AGENT_STOP: the server closed the stream` | 변환 서버가 도중에 죽었다 | `tail -5 /tmp/neon-proxy/serve.log` 의 출력과 함께 멈추고 보고한다. |
| `WORK_DIR_NOT_MINE` | `/tmp/neon-proxy` 를 다른 사용자가 만들어 두었다 | 멈추고 보고한다. |
| `NP_AGENT_STOP: no final answer after` | 모델이 30단계 안에 끝내지 못했다 | 다시 실행하지 않는다. S5.6 으로 가서 지금까지의 변경을 사용자에게 보여 준다. |
| `REPO_NOT_FOUND` | 저장소 경로가 틀렸다 | S1.1 로 돌아간다. |
| OpenCode 의 `Error:` 뒤에 `the model did not follow the reply format` | 모델이 형식을 세 번 연속 지키지 않았다 | S6.5 를 한 번만 다시 실행한다. 또 나오면 멈추고 보고한다. |
| OpenCode 가 패키지를 받지 못한다는 오류 (`npm`, `registry`, `ENOTFOUND`, `fetch failed`) | 사내 망에서 패키지 저장소에 닿지 못한다 | 6장을 그만둔다. 보고에 `OpenCode: 패키지 내려받기 실패` 라고 적는다. 5장의 소형 에이전트는 영향이 없다. |
