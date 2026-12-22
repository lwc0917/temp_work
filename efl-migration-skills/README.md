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

## 5. 권장 설정의 근거

2026년 12월에 실제 Tizen 변환 사례와 실행 채점 문제로 측정했다.

- **문제**: 27개. 실제 패키지 12건(app-svc, ise-engine-anthy, team-application, mediatransporter, SDL2, download-provider, e-mod-tizen-effect, e-mod-tizen-wl-textinput, e-mod-tizen-processmgr, enlightenment 등)은 GBS 빌드와 링크 검사로, 합성 모듈 7건은 숨긴 동작 테스트로, 8건은 멈춤·보고 규칙 준수로 채점했다.
- **코드 리뷰**: 실제 변환 11건은 누가 만든 결과인지 가린 채 동작 결함을 따로 찾았다.

| 설정 | 통과 | 실행당 비용 | 실행당 시간 |
|---|---|---|---|
| Sonnet medium | 26/27 | 약 $0.6 | 2.0분 |
| Opus low | 26/27 | 약 $1.4 | 2.4분 |
| Sonnet low | 22회 중 18회 | 약 $0.4 | 1.5분 |
| Sonnet medium, 스킬 없음 | 12/16 | 약 $0.5 | 2.0분 |

- 두 설정이 함께 놓친 1건(기존 type 값의 뜻을 바꾼 경우)은 스킬에 규칙을 넣은 뒤 둘 다 통과했다.
- 가장 큰 문제인 SDL2 비디오 드라이버(16파일, 3,392줄)도 Sonnet medium이 약 $2, 7분에 빌드·링크를 통과했다.
- 스킬 없이 돌린 Sonnet은 창·IME 변환 4건 중 3건에서 없는 `tizen_core_wl_*`·`tizen_core_imf_*` 함수를 지어내 빌드가 깨졌다. tizen-core-wl·imf 작업에는 스킬이 꼭 필요하다.
- 코드 리뷰에서 Eina·Eldbus·메인루프·IME 변환은 Sonnet medium과 Opus low가 갈리지 않았다. 창·이벤트를 여러 파일에 걸쳐 바꾼 2건에서는 Sonnet 결과에만 동작 결함이 1건씩 있었다. 그래서 그 영역만 Opus를 권한다.

### 검증 작업 흐름

스킬을 감사해서 고치고, 실제 변환 사례로 모델·effort별로 돌려 본 뒤, 결과를 스킬에 다시 반영했다.

| 단계 | 한 일 | 결과 |
|---|---|---|
| 1. 정답지 확보 | 공개 gerrit에서 62개 repo를 받아 변환 커밋 230건을 추림 | 최신 스냅샷에서 GBS 빌드가 되는 13건을 평가 문제로 채택 |
| 2. 스킬 감사 | 세 스킬의 심볼·시그니처·예제를 헤더와 실제 변환 커밋에 대조 | 가짜 심볼 0건, 사실 오류 9건 발견 |
| 3. 스킬 수정(v1) | 감사 결함을 사본에서 수정하고 독립 검토 | 원본은 v0로 보존 |
| 4. 평가 환경 제작 | 사용자 설정을 뺀 `claude -p` 실행기와 채점기 제작, 문제 28개 확정 | 정답과 일부러 망가뜨린 버전으로 채점기 검증 |
| 5. 계획 승인 | 서브에이전트 패널 3명이 검증 계획 심사 | 지적 사항 반영 후 승인 |
| 6. 평가 실행 | 모델 2종 × effort 5단계 격자, 전 문제 비교, 스킬 유무 비교 | 총 191회 실행 |
| 7. 눈가림 심사 | 실제 변환 11건을 누가 만들었는지 가리고 동작 결함 심사 | 빌드로 안 잡히는 결함 확인 |
| 8. 스킬 개선(v2) | 평가·심사에서 나온 규칙 8가지 추가, 해당 문제 재실행 | 사실 확인 뒤 최종 스킬에 반영 |
| 9. 리포트·배포 | 평가 리포트 작성, 이 저장소에 스킬과 한글 안내서 게시 | 이 폴더 |

문제 28개 중 1개(dali-adaptor window-base)는 빌드 채점이 불가능해 점수에서 뺐다. 그래서 위 표의 통과 수는 27개 기준이다.

### 한계

- 대부분의 조합을 한 번씩만 돌렸다. 1문제 차이는 우연일 수 있다.
- 기기에서 실행해 보지 않았다. 판정은 빌드, 링크, 동작 테스트(메인루프·Eina·Eldbus), 코드 리뷰까지다.
- 평가 조건은 "모델이 빌드를 돌릴 수 없고 스킬만 받은 상태"였다. 실제 작업에서는 빌드 오류를 보고 고칠 수 있으므로 결과가 더 좋을 수 있다.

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
