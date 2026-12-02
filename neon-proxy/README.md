# neon-proxy — 채팅 전용 모델을 코딩 에이전트의 모델로 쓰기

> 한 줄 요약: 채팅에서만 쓸 수 있는 모델(예: Gemini Enterprise 채팅의 Gemini 4 Neon)을 OpenAI 호환 모델 서버처럼 보이게 만든다. OpenCode 같은 에이전트가 이 서버에 붙으면, 채팅 모델이 직접 파일을 찾아 읽고, 고치고, 명령 결과를 보고 다음 행동을 정한다.

| | neon-bridge (옆 폴더) | neon-proxy (이 폴더) |
|---|---|---|
| 채팅 모델의 역할 | 받은 파일을 고쳐서 돌려준다 | 에이전트의 두뇌. 도구를 스스로 고른다 |
| 어떤 파일을 볼지 | 로컬 에이전트(약한 모델)가 골라 준다 | 채팅 모델이 직접 찾는다 |
| 한 작업의 왕복 | 1~3번 | 5~30번 |
| 사람이 끼는 곳 | 적용 전 승인 | 시작과 끝 |
| 맞는 일 | 범위가 분명한 수정, 리뷰 | 원인 찾기, 여러 파일에 걸친 수정 |

채팅 모델에 닿는 길은 두 가지다. 둘 다 같은 서버가 처리하고, 켤 때 고른다.

| | 길 A: 공식 API | 길 B: 브라우저 채팅 화면 |
|---|---|---|
| 방법 | Gemini Enterprise 의 StreamAssist API 를 내 계정 토큰으로 부른다 | Orca 내장 브라우저의 채팅 화면에 글을 넣고 답을 읽는다 |
| 필요한 것 | `gcloud` 로그인(또는 토큰), 프로젝트·위치·앱 ID | 채팅 화면에 로그인된 Orca |
| 속도 | API 응답 시간 그대로 | 한 번에 10초 이상 (화면 조작 포함) |
| 화면이 바뀌면 | 영향 없음 | 깨질 수 있다 |
| 모델 지정 | 요청에 모델 ID 를 넣는다 (받아 주는지는 시험해야 안다) | 화면의 모델 선택기에서 고른다 |
| 이 저장소에서 검증한 범위 | 문서대로 만든 가짜 서버까지만 | 실제 Gemini 채팅 화면까지 |

사내에서 무엇을 어떤 순서로 실행할지는 [RUNBOOK.md](RUNBOOK.md) 에, 에이전트에게 붙여 넣을 글은 [START_PROMPT.md](START_PROMPT.md) 에 있다.

## 동작 방식

```mermaid
%%{init:{'theme':'base','themeVariables':{'primaryColor':'#e8eeff','primaryTextColor':'#1a2238','lineColor':'#44506a','textColor':'#1a2238','clusterBkg':'#f4f7fd','titleColor':'#1a2238'}}}%%
flowchart LR
    U[사용자<br>작업 지시]
    subgraph PC[내 PC]
        AG[코딩 에이전트<br>OpenCode 또는 mini_agent.py<br>도구 실행: 읽기 · 고치기 · 명령]
        NP[np.py serve<br>OpenAI 호환 서버<br>도구 호출을 글 형식으로 변환]
        R[(로컬 저장소)]
    end
    A[길 A<br>StreamAssist API]
    B[길 B<br>Orca 브라우저의 채팅 화면]
    M[채팅 모델<br>예: Gemini 4 Neon]
    U --> AG
    AG -- 요청: 대화 + 도구 목록 --> NP
    NP -- 답: 글 + 도구 호출 --> AG
    AG <--> R
    NP --> A --> M
    NP --> B --> M
    style U fill:#fff4d6,color:#1a2238,stroke:#c9a227
    style AG fill:#e8eeff,color:#1a2238,stroke:#5b74c9
    style NP fill:#d0f0d0,color:#1a2238,stroke:#6fae6f
    style R fill:#f0f0f0,color:#1a2238,stroke:#888888
    style A fill:#ffe3d6,color:#1a2238,stroke:#c9744f
    style B fill:#ffe3d6,color:#1a2238,stroke:#c9744f
    style M fill:#e6d6ff,color:#1a2238,stroke:#8a5bc9
```

1. 에이전트가 대화 내용과 도구 목록(파일 읽기, 고치기, 명령 실행 등)을 서버에 보낸다.
2. 서버가 이것을 글 한 덩어리로 만든다. 도구 목록과 "도구를 쓰려면 이 형식으로 적어라" 는 규칙이 들어간다.
3. 채팅 모델이 답한다. 도구를 쓰고 싶으면 정해진 줄 형식으로 적는다.
4. 서버가 답을 읽어 에이전트가 아는 형식(도구 호출)으로 돌려준다.
5. 에이전트가 도구를 실행하고 결과를 다시 보낸다. 서버는 **새로 생긴 부분만** 같은 채팅에 이어 보낸다.
6. 모델이 도구 호출 없이 글로만 답하면 작업이 끝난다.

채팅 모델에는 함수 호출 기능이 없어서(StreamAssist 문서에 호출자가 도구를 정의하는 항목이 없다), 도구 호출을 글로 흉내 낸다. 모델이 적는 형식은 이렇다.

````text
@@@NP_BEGIN_3c898f
파일을 먼저 읽겠습니다.
@@@NP_CALL_3c898f read_file
@@@NP_ARG_3c898f path
shop/cart.py
@@@NP_END_3c898f
@@@NP_DONE_3c898f
````

- 값은 따옴표나 이스케이프 없이 그대로 적는다. 코드에 따옴표·역슬래시·들여쓰기가 섞여도 깨지지 않게 하려는 것이다.
- 줄마다 붙는 6자리 번호는 요청마다 새로 만든다. 답이 끝까지 왔는지, 이번 요청의 답인지 이것으로 가린다.

## 안전장치

| 상황 | 서버가 하는 일 |
|---|---|
| 형식이 틀린 답 (없는 도구, 빠진 필수 값, 닫지 않은 블록) | 무엇이 틀렸는지 적어 같은 채팅에 다시 요청한다. 2번까지. 그래도 틀리면 에이전트에 오류로 돌려준다 |
| 화면이 긴 글을 잘라서 모델이 끝을 못 봄 | 모델이 다른 번호로 답하는 것을 보고 `WRONG_ID_REPLY` 로 바로 멈춘다 |
| 도구 결과가 너무 김 (예: `find /`) | 3만 자를 넘으면 가운데를 잘라 낸다 (`--clip`) |
| 대화가 시작된 뒤 입력창 이름이 바뀜 | 화면에 입력창이 하나뿐이면 그것을 쓴다. 그래도 못 보내면 새 채팅을 열어 전체 대화를 다시 보내고, 그 뒤로는 계속 그렇게 한다 |
| 에이전트가 예전 대화 내용을 고쳐서 다시 보냄 | 이어 보내지 않고 새 채팅에서 전체를 다시 보낸다 |
| 답이 오래 걸림 | 에이전트 연결이 끊기지 않게 10초마다 빈 신호를 보낸다 |
| 서버 접근 | 기본값은 `127.0.0.1` 에서만 받는다 (`--host` 로 바꾸지 않는다). `Content-Type: application/json` 이 아닌 요청은 거부한다. `--api-key` 로 키를 걸 수 있다 |
| 작업 폴더 | 보낸 글과 받은 답이 남으므로 본인만 읽게(700) 만든다 |

`mini_agent.py` 는 `--repo` 폴더 밖과 `.git` 을 읽거나 쓰지 않고, `--allow-run` 을 주지 않으면 명령을 실행하지 않는다.

## 쓰기 전에 알아야 할 것

- **에이전트가 읽는 것은 전부 채팅 서비스로 간다.** 파일 내용, 명령 출력, 경로가 모두 포함된다. 명령 실행을 허용하면 모델이 저장소 밖의 것도 읽을 수 있다. 실제로 시험 중에 모델이 `find / -name pytest` 를 실행해 PC 의 폴더 이름 목록이 채팅에 올라갔다.
- **OpenCode 는 `AGENTS.md` / `CLAUDE.md` 를 모델에게 함께 보낸다.** 홈 폴더의 것도 포함된다. `OPENCODE_DISABLE_CLAUDE_CODE=1` 로 `~/.claude` 쪽은 끌 수 있다.
- **길 B 는 채팅 화면을 자동으로 조작한다.** 회사 정책에서 허용하는지 먼저 확인한다.
- **요청 수가 많다.** 작업 한 건이 5~30번의 요청이다. 채팅 사용 한도나 좌석 크레딧에서 차감되는지는 문서에서 확인하지 못했다.
- **길 B 는 채팅을 하나만 쓴다.** OpenCode 가 대화 제목을 만들려고 따로 보내는 요청 때문에 첫 요청은 새 채팅을 두 번 연다. `small_model` 을 다른 모델로 돌리면 피할 수 있다.
- **모델이 정말 Neon 인지 서버는 확인하지 못한다.** 길 A 에서 모델 ID 를 받아 줬다는 것과 Neon 이 답했다는 것은 다르다. 길 B 는 화면의 모델 선택기에 고른 이름이 보이는지까지만 확인한다.

## 어떤 에이전트를 붙일 수 있나

| 에이전트 | 가능 여부 | 이유 |
|---|---|---|
| OpenCode | 된다 | OpenAI Chat Completions 형식의 서버를 설정으로 추가할 수 있다. 1.19.6 에서 확인 |
| `mini_agent.py` (이 폴더) | 된다 | 이 서버를 시험하려고 만든 작은 에이전트. 도구 6개 |
| Codex CLI | 안 된다 | Responses API 형식만 받는다 (`wire_api = "chat"` 은 없어졌다). 이 서버는 그 형식을 구현하지 않았다 |
| Claude Code | 안 된다 | Anthropic Messages 형식을 쓴다. 구현하지 않았다 |
| Gemini CLI | 안 된다 | Gemini API 형식을 쓴다. 구현하지 않았다 |

OpenCode 설정 예시는 `examples/` 에 있다. `opencode.v1.json` 은 OpenCode 1.19.6 으로 실제 실행해 확인했다. `opencode.v2.json` 은 2.x 문서의 예시를 따라 적었고 실행해 보지 못했다. OpenCode 1.x 는 처음 실행할 때 `@ai-sdk/openai-compatible` 패키지를 내려받으므로 사내 망에서 막힐 수 있다. 그때는 `mini_agent.py` 를 쓴다.

## 명령

```bash
python3 scripts/np.py doctor                      # 이 PC 에 무엇이 있는지
python3 scripts/np.py api-ids                     # 채팅 탭에서 프로젝트·위치·앱 ID 찾기
python3 scripts/np.py api-probe --project P --location global --engine E [--model ID]
python3 scripts/np.py selftest --backend api|browser [--quick]
python3 scripts/np.py serve --backend api|browser [--history delta|full] [--port 8787]
python3 scripts/mini_agent.py --repo /저장소 --task "..." [--allow-run]
python3 tests/test_np.py                          # 오프라인 테스트
```

| 명령 | 하는 일 | 마지막 줄 |
|---|---|---|
| `doctor` | Python, nb.py, Orca, gcloud, 저장된 설정 확인 | `NP_DOCTOR_OK browser=.. gcloud=.. token_env=.. api_config=..` |
| `api-ids` | 열린 탭의 통신 주소에서 ID 를 찾는다 | `NP_IDS_OK found=N` |
| `api-probe` | 토큰 → 기본 호출 → 대화 잇기 → 모델 지정 → 6만 자 → 도구 형식 순서로 시험하고, 되는 설정을 저장한다 | `NP_PROBE_OK basic=yes session=.. model=.. large=.. format=..` |
| `selftest` | 서버를 띄우고 소형 에이전트로 파일 읽기와 글자 단위 파일 쓰기를 시킨다 | `NP_SELFTEST_OK steps=2` |
| `serve` | 모델 서버 (`/v1/chat/completions`, `/v1/models`) | `NP_SERVE_OK listening on ...` |

`api-probe` 의 값 읽는 법:

| 값 | 뜻 |
|---|---|
| `session=no` | 대화를 이어 가지 못한다. `--history full` 로 매번 전체를 보낸다 |
| `model=<ID>` / `rejected` / `not-tested` | 지정한 모델 ID 를 받아 줬다 / 거부했다 / 시험하지 않았다 |
| `large=yes` / `attach` / `no` | 6만 자를 그대로 받는다 / 파일로 올려야 받는다(자동 적용) / 못 받는다 |
| `format=yes` | 도구 호출 형식을 한 번에 지켰다 |

저장 위치:

- API 설정: `~/.config/neon-proxy/api.json` (`NP_CONFIG` 로 바꿀 수 있다). 토큰은 저장하지 않는다.
- 작업 폴더: `/tmp/neon-proxy` (`NP_WORK`). `turns/` 에 모델에게 보낸 글과 받은 답이 그대로 남는다.
- 브라우저 설정: neon-bridge 의 것(`~/.config/neon-bridge/profile.json`)을 그대로 쓴다.

## 검증 상태

| 항목 | 상태 | 근거 |
|---|---|---|
| 형식 해석, 대화 잇기, 재요청, 서버, 소형 에이전트 | 확인 | 오프라인 테스트 28개 통과 |
| 길 B, 연습용 페이지 (입력 방식 / 첨부 방식) | 확인 | `selftest --quick` 통과 |
| 길 B, 실제 Gemini 채팅 화면 (로그인 안 한 상태, 입력 방식) | 확인 | `selftest` 2단계 통과. 따옴표·역슬래시·들여쓰기가 섞인 파일을 글자 단위로 썼다. 한 번에 9~12초 |
| OpenCode 1.19.6 → 서버 → 실제 Gemini | 일부 확인 | 3번 왕복, 도구 호출 6개가 정상 처리됐다. 4번째에서 도구 결과가 5만 7천 자라 화면이 글을 잘랐다(입력 방식의 한계, 약 3만 2천 자). 이 일로 `WRONG_ID_REPLY` 감지와 결과 자르기를 넣었다 |
| OpenCode 1.19.6 → 서버 → 정해진 답을 내는 가짜 모델 | 확인 | 읽기 → 고치기 → 마지막 답까지 끝났고 테스트가 통과했다. `examples/opencode.v1.json` 으로 실행 |
| 길 A, StreamAssist | 미확인 | 문서의 요청·응답 형식대로 만든 가짜 서버로만 시험했다. 실제 API 는 부르지 못했다 |
| 길 A, 모델 ID 로 Neon 지정 | 미확인 | 문서에 예시 값이 없다. `api-probe` 로 사내에서 확인한다 |
| 길 A, 일반 사용자 권한 | 문서로 확인 | Gemini Enterprise User 역할에 `discoveryengine.assistants.assist` 가 들어 있다 |
| 길 B, Gemini Enterprise 화면 | 미확인 | neon-bridge 는 사내에서 첨부 방식으로 왕복이 됐다. 이 서버로는 아직 안 해 봤다 |
| 같은 채팅에 파일을 여러 번 첨부하며 이어 가기 | 미확인 | 안 되면 `--history full` |
| 실제 모델이 OpenCode 의 긴 프롬프트(2만~6만 자)에서 형식을 끝까지 지키는가 | 일부 확인 | 로그인 안 한 Gemini 로 2만 2천 자까지. Neon 은 미확인 |
| OpenCode 2.x 설정 | 미확인 | 문서 예시대로 적었다 |

길 A 에서 확인하지 못한 것 하나를 따로 적는다. 문서의 응답 예시에는 답 글이 `answer.replies[].groundedContent.content.text` 가 아닌 곳(`diagnosticInfo`)에만 보인다. 서버는 문서의 타입 정의대로 앞의 경로를 읽는다. 실제 응답에서 그 경로가 비어 있으면 `api-probe` 가 `API_EMPTY_ANSWER` 로 멈추고 받은 응답을 `/tmp/neon-proxy/probe-last-reply.json` 에 남긴다. 이 경우 읽는 경로를 고쳐야 한다.

## 참고한 문서

- [StreamAssist REST 참조](https://docs.cloud.google.com/gemini/enterprise/docs/reference/rest/v1/projects.locations.collections.engines.assistants/streamAssist)
- [StreamAssist 로 답 받기](https://docs.cloud.google.com/gemini/enterprise/docs/get-answers-from-streamassist)
- [Gemini Enterprise 접근 제어](https://docs.cloud.google.com/gemini/enterprise/docs/access-control)
- [OpenCode 모델 설정](https://opencode.ai/docs/models)
