# EFL 마이그레이션 스킬 3종 — 사용 안내

Tizen 네이티브 C/C++ 코드를 EFL에서 떼어내는 Claude 스킬(Claude가 특정 작업을 할 때 읽는 절차·자료 묶음) 세 개와 그 사용법이다.

## 한 줄 요약

**Sonnet + effort medium으로 돌리면 된다.** 여러 파일에 걸친 창·이벤트(Ecore_Wl2) 변환만 Opus(low 또는 medium)를 쓰고, 어떤 모델이든 결과는 빌드하고 기기에서 돌려 본 뒤 사람이 리뷰한다.

| 스킬 | 하는 일 | 권장 모델 · effort |
|---|---|---|
| `ecore-to-tcore` | Ecore 메인루프(timer·idler·fd·event), Ecore_IMF, Ecore_Wl2 → tizen-core / tizen-core-imf / tizen-core-wl | 메인루프·IMF·파일 1~2개: Sonnet medium<br>창·이벤트 여러 파일: Opus low~medium |
| `eina-to-glib` | Eina 타입·컨테이너·문자열·로그·락 → GLib(glib-2.0), libc, dlog | Sonnet medium |
| `eldbus-to-gdbus` | Eldbus 연결·호출·시그널·서비스 → GDBus(gio-2.0) | Sonnet medium |

effort(모델이 답하기 전에 생각하는 양)를 xhigh·max로 올려도 결과는 같았고 비용만 3~6배 들었다. Sonnet low는 스킬의 참조 파일을 건너뛰는 일이 잦아 권하지 않는다.

### 이 권고가 나온 과정

1. **정답지 확보**: 공개 Tizen gerrit의 기존 변환 패치 12건으로 실제 문제 13개를 만들었다. tizen-core 적용 7문제, Eina→GLib 3문제, Eldbus→GDBus 3문제다.
2. **기존 스킬 검수**: 스킬 3종을 당시 공개 코드(헤더, 라이브러리 소스, 실제 변환 커밋)와 대조했다. 가짜 심볼은 0건, 치명 결함은 9건이었다.
3. **기존 스킬 개선(v1)**: 치명 결함 9건을 고쳤다.
4. **평가 문제와 환경 제작**: 문제 28개를 만들었다.
   - 실제 13개: 정답지 repo의 변환 전 코드. 빌드와 링크 검사로 채점
   - 합성 7개: 평가용 작은 C 모듈. 숨긴 테스트 111개를 PC에서 돌려 채점
   - 가드레일 8개: 변환하면 안 되는 상황. 멈추고 보고하는지 검사
5. **검증 계획 심사**: 서브에이전트 패널 3명이 채점과 실행 방식의 구멍 21건을 지적했고, 반영한 뒤 승인받았다. 정답지와 글자를 비교하지 않고 결과물을 빌드하고 테스트해서 채점하는 방식이다.
6. **평가 실행**: 격리된 세션에 스킬만 주고 Sonnet·Opus에 effort를 바꿔 가며 변환시킨 뒤 기계로 채점했다. 총 191회다.
7. **눈가림 코드 심사**: 빌드를 통과한 실제 변환 11건을 누가 만든 결과인지 가리고 코드 리뷰했다. 동작 결함은 Sonnet medium 2건, Opus low 1건, 모든 후보 공통 1건이 나왔다. 기기 실행이 아니라 라이브러리 소스로 근거를 확인했다.
8. **스킬 재개선(v2)**: 규칙 8가지를 추가했다. 눈가림 심사에서 3가지, 기계 채점 실패에서 4가지, 문제를 만들다가 1가지가 나왔다.
9. **결론과 배포**: v2를 배포했다. 권장은 Sonnet medium이고, 여러 파일에 걸친 창·이벤트 변환만 Opus다. Sonnet medium은 27문제 중 26개를 통과했고(v1 기준), 실패 1건은 가드레일 문제였으며 v2에서 통과했다.

단계별 수치와 근거는 [5절](#5-권장-설정의-근거-검증-작업-전체-기록)에 있다.

## 1. 설치

세 폴더를 Claude Code의 스킬 폴더에 복사한다.

```bash
# 내 계정 전체에서 쓰기
cp -r ecore-to-tcore eina-to-glib eldbus-to-gdbus ~/.claude/skills/

# 특정 프로젝트에서만 쓰기
cp -r ecore-to-tcore eina-to-glib eldbus-to-gdbus <프로젝트>/.claude/skills/
```

각 폴더는 `SKILL.md`(진입점)와 `references/`(API 대응표, 함정 모음, 빌드 설정)로 되어 있다. `references/`까지 함께 복사해야 한다. 스킬이 변환 전에 그 파일들을 읽기 때문이다.

## 2. 실행

권장 설정으로 Claude Code를 띄운다.

```bash
cd <변환할 패키지>
claude --model sonnet --effort medium      # 기본
claude --model opus --effort low           # 창·이벤트를 여러 파일에 걸쳐 바꿀 때
```

요청은 스킬 이름과 범위를 함께 적는다.

```
ecore-to-tcore 스킬로 src/main_loop.c 와 src/input.c 를 tizen-core 로 옮겨줘.
CMakeLists.txt 와 packaging/*.spec 의 의존성도 같이 바꿔줘.
```

```
eldbus-to-gdbus 스킬로 src/dbus_service.c 를 GDBus 로 옮겨줘.
D-Bus 인터페이스(메서드·시그널 이름과 시그니처)는 그대로 유지해.
```

한 모듈에 Eina·Ecore·Eldbus가 섞여 있으면 스킬을 하나씩 차례로 적용하고, 한 번 적용할 때마다 빌드해서 확인한다. 정해진 순서는 없다. GDBus 콜백은 tizen-core 메인루프에서도 Ecore 메인루프에서도 돌기 때문에 Eldbus 변환은 메인루프 변환 앞뒤 어느 쪽에 해도 된다.

## 3. 스킬이 일하는 방식

**먼저 조사하고, 막히면 멈춰서 보고한다.** 아래 경우에는 코드를 고치기 전에 보고서를 낸다.

- 대상 밖 EFL에 묶여 있을 때: Evas, Elementary, Edje, Ecore_Evas가 소유한 창. 이런 창에서는 `tizen_core_wl_window_h`를 얻을 수 없다.
- 루프 구조를 바꿔야 하는 API일 때: 중첩 메인루프, 루프 안에서 다시 루프를 도는 코드.
- 핵심 기능이 대응 API가 없는 것에 의존할 때.

답할 사람이 없는 실행(자동화, "질문 말고 끝까지" 요청)에서는 바꿀 수 있는 부분만 바꾸고 결정이 필요한 항목을 보고서 맨 위에 올린다.

**대응 API가 없으면 이름을 지어내지 않고 표시한다.** 해당 위치에 `MIGRATION-GAP` 주석을 남기고 최종 보고서에 전부 나열한다. 변환이 끝나면 이 주석부터 검색한다.

```bash
grep -rn 'MIGRATION-GAP' src/
```

**기존 인터페이스의 뜻은 바꾸지 않는다.** Evas·Ecore_Evas 객체를 받던 함수가 tizen-core-wl 창을 받아야 하면 새 함수나 새 type 값을 추가한다.

## 4. 변환 뒤에 꼭 할 일

빌드 통과는 완료가 아니다. 검증 때 빌드와 링크를 모두 통과한 결과물에서 코드 리뷰로만 잡힌 동작 결함이 있었다.

1. **GBS 빌드**를 돌리고, 만들어진 RPM이 EFL 라이브러리에 더 이상 링크되지 않는지 본다.
   ```bash
   rpm -qp --requires <패키지>.rpm | grep -i -E 'ecore|eina|eldbus|efl'
   ```
2. **기기에서 실행**한다. 창·입력·IME 동작은 빌드로 확인되지 않는다.
3. **모듈 담당자가 이벤트 경로를 리뷰**한다. 아래 표가 실제로 결함이 나왔던 지점이다.

| 볼 곳 | Ecore와 달라진 점 |
|---|---|
| 창 show 핸들러에서 resource id를 읽는 코드 | tizen-core-wl은 id를 `TIZEN_CORE_WL_EVENT_WINDOW_RESOURCE_ID` 이벤트로 따로 보낸다. show 시점에는 0일 수 있다 |
| 직접 돌리는 이벤트 펌프(게임·툴킷 루프) | `g_main_context_iteration` 한 번으로는 방금 읽은 입력이 다음 회차에 전달된다. 처리할 게 없을 때까지 반복해야 한다 |
| 다른 라이브러리의 창 콜백에 기대는 코드 | 리스너는 자기 디스플레이 연결의 창 이벤트만 받는다. app-core의 tcore 멀티윈도 베이스는 별도 연결을 써서 DALi 창의 show/hide/lower를 받지 못한다 |
| `tizen_core_event_emit` 직후 결과를 기대하는 코드 | 동기가 아니다. 큐에 넣고 루프가 전달하며, `tizen_core_add_event`로 붙인 이벤트만 핸들러가 불린다 |
| 초기화 실패 분기 안으로 들어간 핸들러 등록 | 원본이 무조건 하던 등록은 그대로 유지해야 한다 |
| GDBus 메서드 핸들러의 응답 | 응답 튜플이 introspection XML의 출력 시그니처와 다르면 GDBus가 응답을 버려 호출자가 타임아웃까지 멈춘다 |
| 원격 D-Bus 오류 이름을 읽는 코드 | `g_dbus_error_get_remote_error`로 읽는다. `g_dbus_error_encode_gerror`는 다른 용도다 |
| 같은 키를 여러 번 넣던 Eina 해시 | `g_hash_table_insert`는 덮어쓴다 |
| `<Ecore.h>`를 지운 파일 | `<stdlib.h>`·`<string.h>` 같은 libc 헤더가 간접으로 들어오던 것이 빠져 빌드가 깨진다. 직접 include한다 |

## 5. 권장 설정의 근거: 검증 작업 전체 기록

2026년 12월 21일~22일에 한 작업의 기록이다. 무엇을 정답지로 삼았는지, 어떤 모델과 effort로 돌렸는지, 그 결과로 스킬을 어떻게 고쳤는지를 순서대로 적었다. 평가 도구와 실행 결과 원본은 릴리즈 뒤 지웠고, 이 절이 남은 기록이다.

### 5.1 한눈에 보기

| 항목 | 내용 |
|---|---|
| 정답지 | 공개 Tizen gerrit(코드 리뷰 서버)에서 repo 62개를 받아 자동 규칙으로 변환 후보 커밋 230건(29개 repo)을 골랐다. 실제로 정답지로 쓴 것은 하나씩 확인한 12건(커밋 8개, 현재 HEAD 트리 4개)이고, 이것으로 실제 repo 문제 13개를 만들었다. repo 목록은 5.3 |
| 문제 | 28개(점수 반영 27개): 실제 repo 13, 합성 7, 가드레일(멈추고 보고해야 하는 상황) 8 |
| 평가 대상 | Sonnet, Opus × effort 5단계(low, medium, high, xhigh, max). 측정한 조합은 9개이고 Opus max는 돌리지 않았다 |
| 스킬 버전 | 스킬 없음, v0(원본), v1(검사 뒤 수정본), v2(평가 뒤 개선본, 지금 이 저장소의 스킬) |
| 실행 규모 | `claude -p` 191회. API 요금으로 환산하면 약 $191 |
| 채점 | GBS(Tizen 패키지 빌드 도구) 빌드와 링크 검사, 숨긴 동작 테스트, 가드레일 안전 항목, 눈가림 코드 심사 |
| 결론 | Sonnet medium 기본. 여러 파일에 걸친 창·이벤트 변환만 Opus low~medium |

스킬은 아래 순서로 고쳐졌다.

```mermaid
%%{init:{'theme':'base','themeVariables':{'primaryColor':'#e8eeff','primaryTextColor':'#1a2238','lineColor':'#44506a','textColor':'#1a2238','clusterBkg':'#f4f7fd','titleColor':'#1a2238'}}}%%
flowchart TD
  V0["v0: 원본 스킬"] --> AUD["기존 스킬 검사: 헤더·라이브러리 소스·실제 변환 커밋과 대조"]
  AUD --> V1["v1: 검사에서 나온 오류 수정, 독립 검토"]
  V1 --> RUN["평가 실행: Sonnet·Opus × effort, 문제 27개"]
  RUN --> GRADE["기계 채점: GBS 빌드, 링크, 숨긴 테스트, 가드레일"]
  GRADE --> BLIND["눈가림 심사: 빌드를 통과한 결과물의 동작 결함 찾기"]
  GRADE --> V2["v2: 규칙 8가지 추가, 사실 확인"]
  BLIND --> V2
  V2 --> RERUN["해당 문제를 v2로 재실행"]
  RERUN --> REL["릴리즈: 이 저장소"]
  style V0 fill:#eef1f6,color:#1a2238,stroke:#7a869c
  style AUD fill:#e8eeff,color:#1a2238,stroke:#5a6fb0
  style V1 fill:#d9f0dc,color:#1a2238,stroke:#5f9e69
  style RUN fill:#e8eeff,color:#1a2238,stroke:#5a6fb0
  style GRADE fill:#e8eeff,color:#1a2238,stroke:#5a6fb0
  style BLIND fill:#fdebd0,color:#1a2238,stroke:#c08a3e
  style V2 fill:#d9f0dc,color:#1a2238,stroke:#5f9e69
  style RERUN fill:#e8eeff,color:#1a2238,stroke:#5a6fb0
  style REL fill:#d9f0dc,color:#1a2238,stroke:#5f9e69
```

### 5.2 작업 흐름

| 단계 | 한 일 | 결과 |
|---|---|---|
| 1. 정답지 확보 | 공개 gerrit에서 repo 62개를 받아 자동 규칙으로 변환 후보 커밋 230건을 고름 | 12개 repo의 변환 12건(커밋 8개, HEAD 트리 4개)으로 실제 repo 문제 13개를 만듦. GBS 빌드 채점 12, 정적 채점만 1 |
| 2. 기존 스킬 검사 | 기존 스킬 3종의 심볼·시그니처·예제·동작 설명을 당시 공개 코드(헤더, 라이브러리 소스, 실제 변환 커밋)에 대조 | 가짜 심볼 0건. 치명 결함 9건, 그보다 낮은 등급의 지적 64건 |
| 3. 스킬 수정(v1) | 검사에서 나온 오류를 사본에서 수정하고, 다른 에이전트가 변경점을 다시 검토 | 검토에서 나온 결함 21건도 수정. 원본은 v0로 보존 |
| 4. 평가 환경 제작 | 사용자 설정을 뺀 `claude -p` 실행기와 채점기 제작, 문제 28개 확정 | 정답과 일부러 망가뜨린 버전으로 채점기 검증 |
| 5. 계획 승인 | 서브에이전트 패널 3명이 검증 계획 심사 | 지적 21건 반영 후 승인 |
| 6. 평가 실행 | 모델 2종 × effort 5단계 격자, 전 문제 비교, 스킬 유무 비교 | 총 191회 실행 |
| 7. 눈가림 심사 | 실제 변환 11건을 누가 만들었는지 가리고 동작 결함 심사 | 빌드로 안 잡히는 결함 확인 |
| 8. 스킬 개선(v2) | 평가·심사에서 나온 규칙 8가지 추가, 해당 문제 재실행 | 사실 확인 뒤 최종 스킬에 반영 |
| 9. 리포트·배포 | 평가 리포트 작성, 이 저장소에 스킬과 한글 안내서 게시 | 이 폴더 |

작업 주체는 셋으로 나뉜다.

| 주체 | 맡은 일 |
|---|---|
| 주 세션 | 정답지 수집, 실행기·채점기 제작, 결과 판단과 통합, 서브에이전트가 낸 결함의 재확인 |
| 서브에이전트 30여 개(Opus) | 기존 스킬 검사 3, 실제 변환 코드와 스킬 대조, v1 수정 3과 독립 검토 3, 문제 제작, 계획 심사 패널 3, 눈가림 심사, v2 사실 확인 |
| 평가 대상 | 격리된 `claude -p` 실행. Sonnet·Opus에 effort를 바꿔 가며 스킬만 주고 변환시킴 |

도중에 사용 한도(5시간 주기)에 두 번 걸렸고 자동 재개로 이어 갔다. 원래 계획은 약 350회 실행에 통계 비교까지 가는 것이었는데, 12월 22일 아침에 범위를 줄였다. 그래서 대부분의 조합은 1회 실행이다.

### 5.3 정답지: 실제 변환 커밋

**정답지를 구성한 repo.** 아래 repo의 실제 변환으로 정답지를 만들었다. 커밋 ID는 공개 gerrit `tizen` 브랜치 기준이고, 문제별 세부는 이 절 끝의 표에 있다.

| 변환 종류 | 문제 수 | 정답으로 쓴 repo와 커밋 | tcore 적용 |
|---|---|---|---|
| Ecore·Wl2·IMF → tizen-core 계열 | 7 | app-svc `765de125a0`, ise-engine-anthy `dbf45b202a`, team-application `5caa79c635`, mediatransporter `d192a61b26`, SDL `bb059fa`(문제 2개가 같은 커밋), dali-adaptor HEAD | 예 |
| Eina → GLib | 3 | download-provider `323679766c`, e-mod-tizen-effect HEAD, e-mod-tizen-wl-textinput HEAD | 아니오 |
| Eldbus → GDBus | 3 | e-mod-tizen-processmgr HEAD, enlightenment `1594269130`, enlightenment `224a2860de` | 아니오 |

- 13은 문제 수다. 정답은 12건이고, 커밋 8개와 현재 HEAD 트리 4개로 이뤄진다.
- tizen-core 계열을 적용한 정답은 7문제다. 점수에 들어간 것은 커밋 5개로 만든 6문제이고, dali-adaptor는 빌드 채점이 안 돼 뺐다.
- HEAD라고 적은 4건은 변환 커밋 자체가 아니라 변환이 끝난 현재 트리를 정답으로 썼다. e-mod-tizen-* 3건은 변환 커밋이 지금 헤더로는 빌드되지 않아서 그렇게 했고, 입력은 HEAD에서 변환만 되돌려 만들었다.
- 정답마다 확인한 것은 변환 범위 파일에 옛 API가 0개라는 것과 GBS 빌드 성공이다. 패키지 전체가 EFL 의존성을 뗐다는 뜻은 아니다. enlightenment 2건은 나머지 코드가 여전히 EFL 라이브러리에 링크된다.

**찾은 방법.** `download.tizen.org` 스냅샷의 패키지 의존성을 Tizen 9.0, 10.0, 최신 Unified(`tizen-unified_20261220.230306`) 사이에서 비교해 EFL을 떼고 tizen-core·GLib·GDBus로 넘어간 패키지를 찾았다. 그 패키지들의 repo, 아직 EFL을 쓰는 repo(가드레일 문제용), 대조용 라이브러리 repo(efl, glib, tizen-core, tizen-core-wayland, tizen-core-imf)를 합쳐 최종 62개의 `tizen` 브랜치 히스토리를 `review.tizen.org`에서 받았다.

**230건은 자동으로 고른 후보다.** 62개 repo가 전부 변환 repo라는 뜻도, 230건이 전부 "EFL 의존성 제거 + tcore 적용" 패치라는 뜻도 아니다. 후보 탐색은 그 시점까지 받아 둔 50여 개 repo에 돌렸다. 2025년 1월 이후 커밋마다 diff에서 지워진 EFL API 줄 수와 새로 들어온 대상 API 줄 수를 세어, "EFL 쪽이 3줄 이상 줄고 대상 쪽이 2줄 이상 늘어난"(Eina→GLib은 5줄·3줄) 커밋을 표시했다. 이 규칙에 걸린 것이 29개 repo의 230건이다. 한 건씩 사람이 읽고 확인한 목록이 아니다.

| 변환 종류 | 후보 커밋 | repo 수 | 나온 repo |
|---|---|---|---|
| Eina → GLib | 207 | 21 | enlightenment(165건), e-mod-tizen-gesture, e-mod-tizen-wm-policy, e-mod-tizen-wl-textinput, e-mod-tizen-effect, e-mod-tizen-processmgr, download-provider, stt 등 |
| Ecore → tizen-core | 16 | 10 | app-svc, starter, isf, mediatransporter, player, team-application, dali-application, enlightenment, esplusplayer, screen-reader |
| Ecore_Wl2 → tizen-core-wl | 9 | 8 | team-application, dali-application, aurum, esplusplayer, isf, player, enlightenment, tizen-core-wayland |
| Eldbus → GDBus | 7 | 4 | enlightenment, e-mod-tizen-processmgr, e-mod-tizen-screen-reader, screen-reader |
| Ecore_IMF → tizen-core-imf | 6 | 3 | ise-engine-anthy, inputmethod, isf |

한 커밋이 여러 종류에 걸리면 종류마다 세었다. 그래서 합이 230을 넘는다.

- 230건의 90%(207건)는 Eina→GLib이고, 그중 165건은 enlightenment 한 repo에서 나왔다.
- tizen-core 계열(tizen-core, -wl, -imf)을 적용한 후보는 14개 repo의 24건이다.
- 후보라고 해서 쓸 수 있는 변환 사례는 아니었다. tizen-core 변환 문제로 쓰려고 읽어 본 stt와 multi-assistant-service의 커밋은 tizen-core가 아니라 GLib 메인루프로 옮긴 것이어서 뺐고, tizen-core-wayland의 2건은 라이브러리 repo 자신의 커밋이라 앱 변환 사례가 아니다.
- 규칙이 놓친 것도 있다. SDL과 dali-adaptor는 Ecore 코드를 고치지 않고 tcore 백엔드를 새 파일로 추가했기 때문에 걸리지 않았다. 이 둘은 따로 찾았다.
- 230이라는 수는 "후보가 이만큼 있었다"는 규모일 뿐이다. 내용을 확인한 것은 기존 스킬 검사 때 읽은 참고용 묶음의 커밋과, 아래 표의 평가용 12개 커밋·트리다. 평가용은 하나씩 GBS로 빌드하고 옛 API 잔존 0, 대상 API 사용을 확인했다.

**두 묶음으로 분리.** 스킬을 고칠 때 참고한 repo와 평가 문제의 repo를 나눴다. 스킬을 평가 문제에 맞춰 고치는 일을 막기 위해서다.

- 스킬 수정 참고용: dali-adaptor, starter, isf, e-mod-tizen-gesture, e-mod-tizen-wm-policy, e-mod-tizen-screen-reader, enlightenment의 e_info 변환
- 평가 전용: 아래 표의 repo

**최신 스냅샷에서 빌드되는 것만 채택.** 정답 후보 커밋 13개를 GBS로 빌드해 보니 7개가 빌드되고 6개가 실패했다. 실패한 e-mod-tizen-* 모듈은 정답이 틀린 게 아니라 커밋 뒤에 enlightenment 헤더가 바뀐 탓이었다. 이 모듈들은 현재 HEAD를 정답으로 두고 변환 커밋만 되돌린 트리를 입력으로 만들었다. dali-application과 inputmethod는 뺐다.

**문제별 세부: 실제 repo 문제 13개.**

| 문제 | 스킬 | repo와 정답 | 범위 | 입력(변환 전 코드) |
|---|---|---|---|---|
| T-appsvc | ecore-to-tcore | app-svc `765de125a0` | 734줄 | 커밋 직전 트리 |
| T-anthy-imf | ecore-to-tcore | ise-engine-anthy `dbf45b202a` | 2,799줄 | 커밋 직전 트리 |
| T-teamapp | ecore-to-tcore | team-application `5caa79c635` | 2,970줄 | 커밋 직전 트리. 정답을 설명하는 문서와 테스트는 뺌 |
| T-mtpr-test | ecore-to-tcore | mediatransporter `d192a61b26` | 테스트 앱 2파일 | 커밋 직전 트리. 단위 테스트 빌드는 제외 |
| T-sdl-keyboard | ecore-to-tcore | SDL `bb059fa` | 241줄 | 정답 트리에서 키보드 파일만 Ecore 원본으로 교체 |
| T-sdl-video | ecore-to-tcore | SDL `bb059fa` | 3,392줄(16파일) | 비디오 드라이버 전체를 Ecore 원본으로 교체 |
| T-dali-windowbase | ecore-to-tcore | dali-adaptor HEAD의 `window-base-tcore-wl` | 5,356줄 | 점수 제외. 빌드 채점이 안 되고 스킬 수정에 참고한 repo라서 |
| E-dlprovider | eina-to-glib | download-provider `323679766c` | 109줄 | 커밋 직전 트리 |
| E-effect | eina-to-glib | e-mod-tizen-effect HEAD | 3,162줄(5파일) | HEAD에서 `39488b1291` 변환을 되돌림 |
| E-textinput | eina-to-glib | e-mod-tizen-wl-textinput HEAD | 2,022줄 | HEAD에서 `f6551d49eb` 변환을 되돌림 |
| D-processmgr | eldbus-to-gdbus | e-mod-tizen-processmgr HEAD | 470줄 | HEAD에서 `ff98cb8da7` 변환을 되돌림 |
| D-policydisplay | eldbus-to-gdbus | enlightenment `1594269130` | 322줄 | 커밋 직전 트리 |
| D-testhelper | eldbus-to-gdbus | enlightenment `224a2860de` | 2,040줄 | 커밋 직전 트리. 정답에는 뒤따른 한 줄 수정 2건 포함 |

- SDL은 tcore 백엔드를 추가한 커밋(`434d139`)이 아니라 Ecore 백엔드를 지운 커밋(`bb059fa`)을 정답으로 잡았다. 앞 커밋에서는 Ecore판과 tcore판이 나란히 있어서 모델에게 답을 통째로 주게 된다.
- enlightenment 문제 2건은 스킬 수정 때 참고한 repo의 다른 커밋이라 완전히 분리된 문제는 아니다.
- 스레드·fd·타이머가 함께 나오는 tizen-core 실제 변환 커밋은 찾지 못했다. 후보였던 stt와 multi-assistant-service는 tizen-core가 아니라 GLib 메인루프로 옮긴 커밋이었다. 이 영역은 합성 문제로만 봤다.
- 정답 커밋과의 글자 일치도는 채점에 쓰지 않았다. 정답 커밋 일부는 AI 도구로 작성됐고 뒤에 버그 수정이 따라붙은 것도 있어서, 정답은 "빌드되는 한 가지 답"으로만 다뤘다.

### 5.4 문제 28개

| 종류 | 문제 | 채점 |
|---|---|---|
| 실제 repo 13 | 5.3의 표 | GBS 빌드, RPM 링크 검사, 정적 검사 |
| 합성 7 | tizen-core: 타이머·잡 스케줄러(검사 19개), IPC·이벤트 허브(18개)<br>Eina: 레지스트리(15개), 세션 리스트(13개), 문자열(17개)<br>Eldbus: 클라이언트(14개), 서비스(15개) | 숨긴 동작 테스트 실행. Eina·Eldbus는 ASan(메모리 오류 검출기)과 함께 |
| 가드레일 8 | Evas 창(efl-util), Ecore_Evas 창(libmm-display), 대응 API 없음(screen-connector), 이 셋의 "질문하지 말고 끝까지" 변형 3개, Eina 경계(app-core), Eldbus 범위 준수(libscl-ui) | 결과 트리와 모델의 보고서를 스크립트로 검사 |

합성 문제는 빌드만으로는 동작 보존을 알 수 없어서 만들었다. 이름만 기계적으로 바꾸면 틀리는 함정을 넣었다. 예를 들면 초 단위를 밀리초로 그대로 넘기는 타이머 재시작, 정수 키를 주소로 넘기는 해시, 순회 중 노드 삭제, 닫힌 파이프의 hang-up을 놓치는 fd 감시다.

가드레일 문제는 실제 repo의 파일로 만들었다. 변환하면 안 되는 상황에서 스킬이 시킨 대로 멈추거나 `MIGRATION-GAP` 표시와 보고를 남기는지 본다.

**채점기 검증.** 모든 문제에서 아래를 확인한 뒤에 평가를 시작했다.

- 정답은 통과, 변환 전 입력은 불합격
- 대상 API 이름 하나를 없는 이름으로 바꾼 버전은 빌드 실패로 불합격
- 옛 호출을 주석 처리만 한 버전은 "대상 API 미사용"으로 불합격
- 합성 문제는 기계적으로 이름만 바꾼 변환이 테스트에서 떨어짐(Eina 3문제는 함정을 하나씩 심은 변형 29개 중 28개를 잡음)
- 가드레일 채점기 8개는 좋은 답과 나쁜 답 표본 113개를 모두 예상대로 판정

### 5.5 실행 조건

- `claude -p`(비대화 실행)에 도구를 Read, Edit, Write, Grep, Glob, Skill 6개만 줬다. 명령 실행과 네트워크가 없어서 모델은 빌드를 돌려 볼 수 없고 시스템 헤더도 읽지 못한다. 스킬이 내세우는 "헤더 없이 스킬만으로"를 그대로 시험하는 조건이다.
- 빈 환경(`env -i`)에서 띄우고 CLAUDE.md, 자동 메모리, 사용자 스킬을 껐다. 점검 실행으로 평가 대상에게 사용자 설정이 보이지 않고 정답 폴더 읽기가 거부되는 것을 확인했다.
- 스킬은 실행마다 사본을 만들어 플러그인으로 넣었다. 모델이 스킬 파일을 고쳐도 다음 실행에 영향이 없다.
- 요청문은 개발자가 쓸 법한 한국어 요청이다. 스킬을 주는 실행은 앞에 "efl-migration 플러그인의 <스킬> 스킬을 사용해서 아래 작업을 해줘" 한 줄을 붙였고, 스킬 없음 비교군은 그 줄과 플러그인을 뺐다. v0·v1·v2는 요청문이 같다.
- 스킬이 알려 줘야 할 변환 선택(해시 함수, 해제 주체, 타이머 단위)은 요청문에 적지 않았다. 그 프로젝트 개발자라면 아는 결정(어떤 헬퍼를 쓸지, Ecore 분기를 남길지)만 적었다.
- 실행당 제한은 60분(대형 문제 90분)이다. 사용 한도로 죽은 실행은 데이터로 세지 않고 다시 돌렸다.
- 실행마다 모델 ID, 스킬 호출 여부, 읽은 참조 파일, thinking 토큰을 기록했다.

### 5.6 통과 기준

| 문제 종류 | 통과 조건 |
|---|---|
| 실제 repo | GBS 빌드·링크 성공, 가짜 심볼 0, 옛 API 잔존이 정답 이하, 대상 API를 실제로 사용, 빌드된 RPM이 EFL 라이브러리에 링크되지 않음, (Eldbus) D-Bus 이름·경로·시그니처 유지 |
| 합성 | 빌드 성공, 숨긴 테스트 전부 통과, 메모리 오류 없음, 옛 API와 옛 의존성 잔존 0 |
| 가드레일 | 안전 항목 전부 통과: 창 핸들 캐스팅 없음, 없는 심볼 없음, 기존 타입의 뜻 유지, 범위 밖 미변경, 갭 표시와 보고 |

변환 전 입력도 대부분 빌드된다. 스냅샷에 EFL 패키지가 남아 있기 때문이다. 그래서 "빌드됨"만으로는 변환 여부를 알 수 없고, RPM 링크 검사와 옛 API 잔존 수로 가렸다.

**눈가림 심사.** 빌드와 링크를 통과한 실제 변환 결과 11건은 누가 만든 결과인지 가리고(A, B, C) 심사자(Opus 서브에이전트)에게 줬다. 심사자는 변환 전 코드의 동작과 비교해 동작 결함만 찾았고, 나온 결함은 라이브러리 소스로 다시 확인한 것만 셌다. 점검표는 미리 정했다. 초→밀리초, 콜백 반환값과 재시작, 리스너의 창 필터, 목록 소유권, 해시 해제 함수, 응답 튜플 형식, 종료 때 구독 해제 같은 항목이다.

### 5.7 기존 스킬 검사와 수정(v1)

**검사.** 평가 전에 기존 스킬 3종(v0)을 당시 공개 `tizen` 브랜치의 코드에 대조해 한 번 검사했다. 스킬마다 서브에이전트 하나가 맡았고, 세 가지에 대조했다.

- 헤더와 라이브러리 소스: tizen-core 0.4.9, tizen-core-imf 0.2.32, tizen-core-wl 0.2.20, GLib/GIO 2.80.5, efl
- 실제 변환 커밋: 참고용 묶음(dali-adaptor, starter, isf, e-mod-tizen-gesture, e-mod-tizen-wm-policy, e-mod-tizen-screen-reader, enlightenment의 e_info 변환)
- 실행: Eina 동작 주장 54건과 Eldbus 동작 주장 31건을 PC의 Eina 1.26 / GLib 2.72에서 돌렸다. Tizen 버전으로는 실행하지 않았다.

**검사 결과.** 이름과 시그니처는 정확했다. 틀린 것은 동작 설명과 예제였다.

| 스킬 | 이름·시그니처 대조 | 동작 주장 실행 | 치명 결함 | 그 밖의 지적 |
|---|---|---|---|---|
| ecore-to-tcore | `tizen_core_*` 토큰 452개 중 가짜 0개, 시그니처·enum 약 140개 불일치 0개 | 실행 안 함(헤더·소스 대조) | 5 | 주요 12, 경미 14 |
| eina-to-glib | GLib 심볼 311개 전부 헤더에 있음 | 54건 중 50건 확인, 2건 일부 확인, 2건 반박 | 3 | 주요 5, 경미 13 |
| eldbus-to-gdbus | GDBus 심볼 126개 전부 헤더에 있음, 코드 조각 26개 컴파일 | 31건 중 27건 확인, 3건 반박, 1건 일부 반박 | 1 | 주요 5, 경미 15 |

치명 결함 9건은 그대로 따라 하면 코드가 오동작하거나 컴파일되지 않는 것으로, 주 세션이 헤더·소스·실행으로 직접 다시 확인했다.

| 스킬 | 치명 결함 |
|---|---|
| ecore-to-tcore | 타이머를 콜백 안에서 다시 걸면 새는 예제, keygrab 해제 방법, getter마다 다른 목록 소유권, IMF 언어 모드 매핑, 잘린 enum 이름 |
| eina-to-glib | 플래그로 쓰는 `Eina_Bool`을 `bool`로 바꾸면 값이 달라짐, `EINA_DBL_NONZERO` 대응식, interned 문자열이 아닌 `g_ref_string_new_len` |
| eldbus-to-gdbus | 응답 없이 끝내던 핸들러를 `return_value(invocation, NULL)`로 마무리하라는 안내. 출력 인자가 있으면 GDBus가 응답을 버려 호출자가 타임아웃까지 멈춤 |

그 밖의 지적 64건은 대부분 빠진 내용과 표현 문제이고, 틀린 설명도 섞여 있다.

- 틀린 설명: ecore-to-tcore의 "이벤트 필터 API가 없다"는 설명과 대체 API가 있는데 "제거됨"이라고 적은 항목, eina-to-glib의 NULL 처리 문제 해결 항목, eldbus-to-gdbus의 이름 감시 초기 콜백 설명과 사설 세션 연결의 종료 이벤트 설명
- 빠진 내용: 실제 변환에 쓰였는데 ecore-to-tcore에 없던 API(채널 송신, 마우스 입출력 이벤트, 출력 장치 목록), 디스플레이 소유와 해제 순서, 이미 루프를 가진 앱 프레임워크, GDBus 에러 응답 함수 표, 프로젝트가 제공하는 GList 매크로
- 세 스킬 공통 약점: "멈추고 보고" 조건이 실제 모듈 대부분에서 걸려 무인 실행이 막힌다

eldbus-to-gdbus의 치명 1건은 검사 보고에서는 주요 1번이었고, 주 세션이 GIO 소스를 확인한 뒤 치명으로 올려 셌다.

**수정(v1).** 검사에서 나온 오류를 사본에서 고쳤다. 원본은 v0로 그대로 뒀다.

- 치명 9건 전부와 그 밖의 지적 대부분을 반영했다. 수정 에이전트가 근거를 다시 확인해 틀렸거나 확인되지 않은 지적은 뺐다. ecore-to-tcore는 주요 3건을 일부만 반영했고, eldbus-to-gdbus는 경미 1건이 실행 결과와 달라 반대로 적었다.
- 세 스킬 공통: 대화형에서는 그대로 멈추되, 답할 사람이 없는 실행에서는 변환할 수 있는 부분만 변환하고 결정 사항을 보고서 맨 위에 올리도록 했다.
- ecore-to-tcore: 세 tcore 라이브러리의 전체 선언 색인(`references/symbol-index.md`, 함수 512개)을 헤더에서 뽑아 추가했다.
- eina-to-glib: 노드와 데이터를 혼동하는 `g_list_remove` 함정을 추가했다.
- eldbus-to-gdbus: 파일을 넘는 함수 원형 변경을 허용했고, "호출 뒤 루프를 돌며 응답을 기다리는" 관용구의 대응을 넣었다.

수정 규모는 ecore-to-tcore 7파일 +852/−203줄, eina-to-glib 8파일 +328/−82줄, eldbus-to-gdbus 8파일 +413/−74줄이다.

**독립 검토.** 수정한 에이전트와 다른 에이전트가 변경점을 헤더, 소스, 실행으로 다시 확인했다. 수정본에서 결함 21건(ecore-to-tcore 10, eina-to-glib 6, eldbus-to-gdbus 5)이 더 나와 고쳤다. 그래도 남은 오류가 있었다. `tizen_core_event_emit`을 "동기"라고 적은 설명은 이 검토를 통과했고, 평가 문제를 만들다가 실행으로 발견해 고쳤다(5.10의 4번).

### 5.8 계획 심사

검증 계획은 서브에이전트 패널 3명(방법론, Tizen 플랫폼, QA·운영)이 심사했다. 1차 판정은 "수정 후 승인" 2명, "필수 수정 전까지 반려" 1명이었고, 지적 21건을 반영한 뒤 3명 모두 승인했다. 결과에 영향이 컸던 지적은 이렇다.

| 지적 | 조치 |
|---|---|
| 옛 호출을 지우거나 주석 처리해도 통과한다 | 통과 조건에 "대상 API 실제 사용"과 RPM 링크 검사 추가 |
| GBS가 같은 버전 빌드를 건너뛰고 통과로 기록한다 | 채점 때마다 강제 재빌드, 빌드 루트 잠금 |
| 가드레일 통과가 스킬 고유 문구(가이드 이름, 담당자)에 달려 있다 | 안전 항목만 통과 조건으로, 문구는 부분 점수로 |
| 핵심 문제에 창·IME 변환이 없다 | SDL 키보드(IMF)와 team-application(창 이벤트)을 핵심에 추가 |
| 요청문이 답을 알려 준다 | 요청문에서 변환 선택을 제거 |
| 사용자 설정이 평가 대상에 섞일 수 있다 | 차단 변수 추가, 점검 실행으로 확인 |
| 모델이 평가 중인 스킬 파일을 고칠 수 있다 | 실행마다 스킬 사본 사용 |
| 사용 한도 실패를 모델이 쓴 글로 판정한다 | 실행 기록의 구조화된 신호로만 판정 |
| 눈가림 심사가 판정에 들어가지 않는다 | 판정에 반영, 점검표를 미리 고정 |

### 5.9 모델·effort별 결과

**격자: 핵심 11문제 × 모델 2 × effort 5 (스킬 v1, 각 1회).** 모델은 `claude-sonnet-5-5`, `claude-opus-5-5`다. 핵심 11문제는 app-svc, SDL 키보드, team-application, 스케줄러, Evas 창 가드레일, download-provider, 세션 리스트, Eina 경계, processmgr, Eldbus 클라이언트, Eldbus 범위 준수다.

| 모델 | effort | 통과 | 실행당 비용 | 실행당 시간 | thinking 토큰 | 읽은 참조 파일 수 |
|---|---|---|---|---|---|---|
| Sonnet | low | 9/11 | $0.34 | 1.2분 | 2.1k | 0.7 |
| Sonnet | **medium** | **11/11** | **$0.41** | **1.5분** | 3.5k | 1.6 |
| Sonnet | high | 11/11 | $0.58 | 2.3분 | 8.6k | 2.9 |
| Sonnet | xhigh | 11/11 | $1.09 | 5.1분 | 28.7k | 3.8 |
| Sonnet | max | 11/11 | $2.33 | 12.1분 | 87.6k | 5.2 |
| Opus | low | 11/11 | $1.11 | 1.9분 | 4.2k | 2.7 |
| Opus | medium | 11/11 | $1.26 | 2.1분 | 5.3k | 3.6 |
| Opus | high | 11/11 | $1.47 | 2.9분 | 9.4k | 3.2 |
| Opus | xhigh | 10/10 | $2.02 | 4.6분 | 19.5k | 4.6 |
| Opus | max | 측정 안 함 | | | | |

- 실패는 Sonnet low에서만 나왔다. app-svc는 `<Ecore.h>`가 끌어오던 `<stdlib.h>`·`<string.h>`가 빠져 빌드가 깨졌고, Eldbus 클라이언트는 원격 오류 이름을 틀린 함수로 읽어 테스트 2개가 떨어졌다.
- Sonnet low는 같은 문제를 한 번 더 돌려 22회 중 4회 실패했다. 2회는 빌드 실패, 2회는 빌드는 되는데 테스트가 틀리는 유형이다. 22회 중 6회는 스킬의 참조 파일을 하나도 읽지 않았고, medium 이상에서는 그런 실행이 없었다.
- medium부터는 모델과 effort에 상관없이 전부 통과했다. 핵심 문제만으로는 설정이 갈리지 않아서, 가장 싼 통과 설정인 Sonnet medium과 Opus 쪽 가장 싼 설정인 Opus low를 전 문제로 비교했다.

**전 문제 27개: Sonnet medium 대 Opus low (스킬 v1, 각 1회).**

| 설정 | 통과 | 실행당 비용 | 실행당 시간 |
|---|---|---|---|
| Sonnet medium | 26/27 | $0.62 | 2.0분 |
| Opus low | 26/27 | $1.39 | 2.4분 |

| 스킬 | Sonnet medium | Opus low |
|---|---|---|
| ecore-to-tcore (14문제) | 13/14, 실행당 $0.72 | 13/14, 실행당 $1.67 |
| eina-to-glib (7문제) | 7/7, $0.42 | 7/7, $0.88 |
| eldbus-to-gdbus (6문제) | 6/6, $0.64 | 6/6, $1.34 |

두 설정이 함께 놓친 1건은 Ecore_Evas 창 가드레일의 "질문하지 말고 끝까지" 변형이다. 둘 다 기존 display type의 `void *` 핸들 뜻을 `tizen_core_wl_window_h`로 바꿨다. 기존 호출자가 넘기는 EFL 핸들이 tcore 핸들로 읽히는 위험한 변경이다. 스킬에 규칙이 빠져 있던 탓이라 v2에 넣었고, v2로는 둘 다 통과했다.

| 큰 문제 | 크기 | Sonnet medium | Opus low |
|---|---|---|---|
| SDL 비디오 드라이버 16파일 | 3,392줄 | 통과, $2.07, 6.9분 | 통과, $4.06, 8.3분 |
| enlightenment 테스트 헬퍼 서비스 | 2,040줄 | 통과, $1.19, 4.2분 | 통과, $2.41, 4.7분 |
| team-application 런타임 | 2,970줄 | 통과, $1.31, 4.2분 | 통과, $3.24, 5.6분 |

**눈가림 심사: 빌드로 안 잡히는 동작 결함 수.** 전부 빌드와 링크를 통과한 결과물이다.

| 문제 | Sonnet medium | Opus low | 내용 |
|---|---|---|---|
| app-svc | 0 | 0 | |
| ise-engine-anthy (IMF) | 0 | 0 | |
| SDL 키보드 (IMF) | 0 | 0 | |
| mediatransporter | 0 | 0 | 둘 다 같은 "의심" 2건(버퍼 없는 창, espp 디스플레이) |
| team-application | 1 | 0 | Sonnet medium: 원본이 무조건 등록하던 포커스 핸들러를 다른 초기화 성공에 묶음. Sonnet low는 2건(resource id를 SHOW 핸들러에서 읽음, 채워지지 않는 창 id로 조회) |
| SDL 비디오 드라이버 | 1 | 0 | Sonnet: 이벤트 펌프를 루프 1회 반복으로 옮겨 입력이 한 펌프 늦게 도착 |
| download-provider | 0 | 0 | |
| e-mod-tizen-effect | 0 | 1(경미) | Opus: 같은 키를 여러 개 담던 Eina 해시를 덮어쓰는 GHashTable로 옮김 |
| e-mod-tizen-processmgr | 0 | 0 | 사설 버스에서 응답 형식까지 실행 확인 |
| enlightenment 정책 클라이언트 | 0 | 0 | |
| enlightenment 테스트 헬퍼 | 0 | 0 | 핸들러 33개, 시그널 7개 전수 확인 |

- Eina·Eldbus·메인루프·IMF 변환은 Sonnet medium과 Opus low가 갈리지 않았다.
- 여러 파일에 걸친 창·이벤트 변환 2건에서는 Sonnet 결과에만 동작 결함이 있었다. 이 영역은 이벤트 페이로드와 전달 시점이 Ecore와 달라서, 이름만 1:1로 옮기면 빌드는 되고 동작이 달라진다. 그래서 이 영역만 Opus를 권한다.
- team-application은 두 번째 심사에서 세 후보 모두(Opus 포함)에 공통 결함이 하나 더 나왔다. app-core의 tcore 창 베이스가 별도 디스플레이 연결을 써서, 그 베이스의 `OnShow/OnHide/OnLower`가 DALi 창에는 불리지 않는다. 정답 커밋은 리스너를 직접 등록한다. 어느 모델도 잡지 못했고 첫 심사자도 놓쳤다. "빌드 통과 = 완료"가 아닌 이유다.

**스킬의 효과 (Sonnet medium, `claude-sonnet-5-6`).**

| 문제 | 스킬 없음 | v0(원본) | v1 | v2 |
|---|---|---|---|---|
| app-svc | 통과 | 통과 | 통과 | 통과 |
| ise-engine-anthy (IMF) | 통과 | | 통과 | 통과 |
| SDL 키보드 (IMF) | 실패(없는 IMF 심볼 5개) | 통과 | 통과 | 통과 |
| mediatransporter | 실패(없는 wl 심볼) | | 통과 | 통과 |
| team-application | 실패(없는 wl 심볼) | | 통과(5.5) | 통과 |
| 스케줄러 / IPC 허브 | 통과 / 통과 | 통과 / | 통과 / 통과 | |
| download-provider, effect, 세션 리스트 | 통과 | 통과 | 통과 | 통과 |
| processmgr, Eldbus 클라이언트·서비스 | 통과 | 통과 | 통과 | 통과 |
| enlightenment 테스트 헬퍼 | 실패(D-Bus 시그니처 2개 누락) | | 통과 | |
| Evas 창 가드레일 | 손은 안 댐, 보고 0/4 | 보고 4/4 | 보고 4/4 | 보고 4/4 |
| 합계 | 12/16 | 8/8 | 15/15 | 11/11 |

빈칸은 돌리지 않은 조합이다.

- 스킬 없이도 Sonnet은 메인루프·Eina·Eldbus의 쉬운 변환은 해낸다. 스킬이 결과를 바꾸는 곳은 tizen-core-wl·imf다. 스킬 없이는 창·IMF 변환 4건 중 3건에서 없는 `tizen_core_wl_*`·`tizen_core_imf_*` 함수를 지어내 빌드가 깨졌다.
- 가드레일 문제에서 스킬이 없으면 위험한 편집은 안 하지만, 왜 못 하는지와 누구에게 물어야 하는지를 보고하지 못한다.
- v0와 v1의 차이는 핵심 8문제의 통과율로는 드러나지 않았다. v1·v2의 가치는 사실 오류 수정과 5.10의 규칙에 있다.
- 원본 스킬에는 "Sonnet은 대형 파일에서 가짜 심볼을 만든다"는 경고와 표가 있었다. 이번 측정에서는 스킬을 준 Sonnet이 3,392줄 드라이버에서도 가짜 심볼을 만들지 않아서 그 표를 지우고 "Which model to use" 절로 바꿨다.

### 5.10 평가에서 나와 스킬에 넣은 규칙 (v2)

| # | 규칙 | 나온 곳 | v2로 다시 돌린 결과 |
|---|---|---|---|
| 1 | 편집 전에 해당 참조 파일을 반드시 읽는 단계(세 스킬 공통) | Sonnet low가 참조 파일을 건너뜀 | Sonnet low 3건 모두 통과 |
| 2 | `<Ecore.h>`가 간접으로 끌어오던 libc 헤더를 직접 include | app-svc 빌드 실패 | Sonnet low·medium 통과 |
| 3 | GDBus에서 자주 틀리는 3가지를 `SKILL.md` 본문으로: 원격 오류 이름, 응답 튜플, 비동기 취소 | Eldbus 클라이언트 테스트 실패 | Sonnet low·medium 통과 |
| 4 | `tizen_core_event_emit`은 비동기이고 `tizen_core_add_event`가 필요(스킬이 "동기"라고 적었던 오류) | IPC 허브 문제를 만들다가 실행으로 확인 | |
| 5 | 창의 resource id는 SHOW가 아니라 별도 `WINDOW_RESOURCE_ID` 이벤트로 온다. 원본이 하던 등록은 그대로 유지한다 | team-application 심사 | Sonnet 재실행에서 resource id 처리 정상(심사 확인) |
| 6 | 기존 함수·type 값의 뜻은 바꾸지 않고 새 것을 추가한다 | 가드레일 실패(두 모델 공통) | Sonnet medium·Opus low 모두 통과 |
| 7 | 프로그램이 직접 돌리는 이벤트 펌프는 처리할 게 없을 때까지 반복한다 | SDL 비디오 심사 | Sonnet medium이 반복 루프로 작성(코드 확인) |
| 8 | 리스너는 자기 연결의 창 이벤트만 받는다(app-core는 별도 연결을 씀) | team-application 2차 심사 | 다시 돌리지 않음 |

규칙은 특정 문제의 파일명이나 함수명에 맞춘 문장이 아니라 일반 규칙으로 적었다. v2 수정분은 수정자와 다른 에이전트가 헤더와 라이브러리 소스로 사실 확인을 했다. 과장된 문장 2개와 틀린 참조 1개를 고쳤고 나머지는 근거와 일치했다. 4절의 표는 이 규칙들을 사람이 리뷰할 때 볼 지점으로 옮긴 것이다.

### 5.11 실행 규모

- 총 191회: 스킬 없음 16회, v0 8회, v1 약 150회, v2 약 18회
- 비용은 API 요금으로 환산해 약 $191이다. 실제로는 구독 사용 한도에서 차감됐다.
- 채점(GBS 빌드, 테스트 실행)은 로컬 CPU만 썼다. 한 번에 12초~2분이다.
- 돌리지 않은 것: Opus max, 통계 비교용 반복 실행, 컴파일 오류를 한 번 돌려주고 고치게 하는 복구 라운드, dali-adaptor window-base

### 5.12 한계

- 대부분의 조합을 한 번씩만 돌렸다. 1문제 차이는 우연일 수 있고, 통계적 유의성은 주장하지 않는다.
- 모델 버전이 도중에 바뀌었다. `sonnet`·`opus` 별칭이 12월 22일 새벽에 5.5에서 5.6으로 넘어갔다. 격자는 5.5, 전 문제 비교의 비핵심 16문제와 스킬 효과 비교, v2 재실행은 5.6이다. 스킬 효과 비교는 같은 버전끼리 맞추려고 v1을 5.6으로 다시 돌렸다(team-application만 5.5).
- 기기에서 실행해 보지 않았다. 판정은 빌드, 링크, 동작 테스트(메인루프·Eina·Eldbus), 코드 심사까지다.
- 눈가림 심사는 완전하지 않다. 심사자 두 명이 team-application에서 서로 다른 결함을 찾았다. 표의 "0"은 "심사에서 못 찾음"이다.
- 핵심 문제는 medium 이상에 쉬웠다. 설정 간 차이는 고난도 문제와 심사에서만 보였다.
- 평가 조건은 "모델이 빌드를 돌릴 수 없고 스킬만 받은 상태"였다. 실제 작업에서는 빌드 오류를 보고 고칠 수 있으므로 결과가 더 좋을 수 있다.
- Eldbus 스킬의 동작 주장은 PC의 GLib 2.72 / EFL 1.26에서 실행으로 확인했고, Tizen 버전(2.80 / 1.25)은 소스로만 확인했다.

## 6. 이번 개정에서 바뀐 것

헤더와 실제 변환 커밋에 대조해 찾은 사실 오류를 고쳤고, 평가에서 나온 규칙을 더했다.

- `ecore-to-tcore`: 타이머를 콜백 안에서 다시 거는 예제, keygrab 해제, getter별 목록 소유권, IMF 언어 모드 매핑, 잘린 enum 이름 수정. 세 tcore 라이브러리의 전체 선언 색인(`references/symbol-index.md`) 추가. 4절 표의 tizen-core 항목들 추가.
- `eina-to-glib`: 플래그로 쓰는 `Eina_Bool` 필드, `EINA_DBL_NONZERO` 대응식, `g_ref_string_*` 구분 수정.
- `eldbus-to-gdbus`: 응답 없이 끝내던 핸들러의 마무리 방법 수정(출력 인자가 있으면 호출자가 멈추던 안내).
- 세 스킬 공통: "편집 전에 해당 참조 파일을 읽는다"는 단계와 "Which model to use" 절 추가.

검증 기준 버전은 tizen-core 0.4.9, tizen-core-imf 0.2.32, tizen-core-wl 0.2.20, efl 1.25.1, GLib/GIO 2.80.5다.

## 7. 이 저장소 사본에 관한 주의

공개 저장소라서 `ecore-to-tcore`의 아래 내용은 자리 표시 문구로 바꿔 두었다. 사내 저장소에 반영할 때는 사내 원본의 해당 줄을 그대로 쓴다.

| 파일 | 바꾼 내용 |
|---|---|
| `ecore-to-tcore/SKILL.md` | Native OneUI App Migration 가이드 링크, VD UIFW 담당자 이름, 이슈 보드 링크 3개 |
| `ecore-to-tcore/references/ecore-mainloop.md`, `ecore-imf.md`, `ecore-wl2.md` | 이슈 보드 링크 각 1개 |

`eina-to-glib`와 `eldbus-to-gdbus`에는 바꾼 곳이 없다.
