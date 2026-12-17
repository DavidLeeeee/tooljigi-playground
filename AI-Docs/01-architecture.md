# 01. 전체 구조

## 1. 구성

```
tooljigi-playground.exe  (Tauri 2, Rust + React)
 ├─ 화면: 테스트 / 툴관리 / 권한관리 / 사람관리 / 로그 / 설정
 ├─ 트레이 아이콘, 전역 단축키(킬 스위치), Windows 알림(승인 요청)
 └─ sidecar 실행: playground-server.exe  (Python 3.12, PyInstaller onedir)
      ├─ HTTP API + 이벤트 스트림 (127.0.0.1, 임의 포트, 시작 토큰)
      ├─ tooljigi 1.0 + 게이트: RBAC, locker, args, budget, approve + 사용자 정의 게이트
      ├─ sink: tool-logger(감사 로그) + 콘솔 이벤트
      ├─ 툴: Windows 조작 / 작업 폴더 / 웹 / 가짜 업무 / Tooljigi Effects
      ├─ AI 에이전트: LangChain create_agent + tooljigi JigiMiddleware
      └─ 저장소: SQLite(playground.db), 감사 로그 JSONL, 진단 로그
```

### 역할 분담

| 영역 | Tauri (Rust + 프런트엔드) | Python 서버 |
| --- | --- | --- |
| 데이터 | 없음 (화면 상태만) | 사람, 역할, 정책, 툴 설정, 로그 전부 |
| 툴 실행 | 없음 | 전부 (tooljigi 경유) |
| 권한 판정 | 없음 | tooljigi |
| 킬 스위치 | 단축키·버튼 → 서버 API 호출. 서버가 응답하지 않으면 STOP 파일을 직접 만든다 | STOP 파일 생성/삭제, 상태 이벤트 |
| 승인 | 승인 창·Windows 알림 표시, 답 전달 | 승인 요청 생성, 답을 기다림(시간 제한) |
| API 키 | 입력창만 | Windows 자격 증명 관리자에 저장(`keyring`) |

## 2. 프로세스와 통신

1. Tauri가 시작하면서 32바이트 임의 토큰을 만든다.
2. 서버 `playground-server.exe`를 띄우고 토큰을 표준입력 첫 줄로 넘긴다(명령줄 인자는 다른 프로세스가 볼 수 있으므로 쓰지 않는다). 설치본은 PyInstaller onedir 폴더를 resources/server/에 넣어 실행하고, 개발 중에는 `uv run`으로 띄운다.
3. 서버는 `127.0.0.1`의 빈 포트에 열고, 실제 포트를 표준출력 첫 줄 `READY port=51234`로 알린다.
4. 프런트엔드는 모든 요청에 `Authorization: Bearer <토큰>`을 붙인다. 이벤트 스트림도 `fetch` 기반 스트리밍으로 같은 헤더를 쓴다(`EventSource`는 헤더를 못 붙이므로 쓰지 않는다).
5. Tauri가 종료되면 sidecar를 종료한다. 서버는 표준입력이 닫히면 스스로 종료한다(고아 프로세스 방지).

### 보안 원칙

- 서버는 `127.0.0.1`만 바인드. 토큰 불일치 → 401. `Origin` 헤더가 Tauri 출처가 아니면 거부(브라우저의 다른 웹페이지가 로컬 서버를 부르는 것 차단).
- API 키는 서버만 다룬다. 화면에는 앞 4자리만 표시. 로그·콘솔·진단 묶음에 원문을 남기지 않는다.
- 툴은 tooljigi 정책과 별개로 함수 안에서도 범위를 제한한다(02 문서).

## 3. 데이터 위치

| 데이터 | 위치 |
| --- | --- |
| 앱 데이터 | `%LOCALAPPDATA%\tooljigi-playground\` |
| SQLite | `...\playground.db` (사람, 역할, 툴 설정, 정책 원본, 가짜 업무 데이터) |
| 정책 파일 | `...\policy\tooljigi.toml` (DB에서 생성, 사람이 읽을 수 있게 저장), `...\policy\tools.lock` |
| 킬 스위치 | `...\policy\STOP` |
| 감사 로그 | `...\logs\audit-YYYY-MM-DD.jsonl` (tool-logger, 날짜별 회전) |
| 진단 로그 | `...\logs\server.log` (회전 5MB × 5) |
| 작업 폴더 | `%USERPROFILE%\Documents\tooljigi-playground\demo-workspace\` (사용자가 탐색기로 볼 수 있게) |
| API 키, 로그 서명 키 | Windows 자격 증명 관리자 (`tooljigi-playground/<provider>`, `tooljigi-playground/log-hmac`) |

## 4. 정책 적용 방식

tooljigi는 핫 리로드가 없다(설정을 한 번 읽는다). 그래서:

- 권한관리·사람관리에서 저장하면 서버가 DB → `tooljigi.toml`을 다시 쓰고 **`Jigi`를 새로 만든다**.
- 진행 중인 요청은 옛 `Jigi`로 끝나고, 다음 요청부터 새 정책이 적용된다. 콘솔에 `SYS policy reloaded (v13)`를 찍는다.
- tool-budget 사용량은 새 `Jigi`로 넘어가야 하므로 `BudgetGate`에 서버 수명 동안 유지되는 `SQLiteStore`를 준다.

## 5. 폴더 구조

```
tooljigi-playground/
├─ AI-Docs/                     설계 문서 (이 폴더)
├─ app/                         Tauri 앱
│  ├─ src-tauri/                Rust: sidecar 관리, 트레이, 단축키, 알림
│  │  ├─ src/main.rs
│  │  ├─ src/sidecar.rs         Python 서버 시작·토큰·종료
│  │  └─ tauri.conf.json
│  ├─ src/                      React + TypeScript
│  │  ├─ pages/                 Test, Tools, Policy, People, Logs, Settings
│  │  ├─ components/console/    검은 터미널 콘솔
│  │  ├─ api/                   PlaygroundClient 인터페이스 + HTTP 구현 (웹판은 Pyodide 구현 추가)
│  │  ├─ platform/              Tauri 전용(트레이, 단축키, 알림)은 여기에만
│  │  └─ styles/
│  └─ package.json
├─ server/                      Python 프로젝트 하나 (패키지 두 개, 09 문서 2026-12-16 결정)
│  ├─ src/playground_core/      순수 Python (웹판에서도 재사용, 11 문서)
│  │  ├─ integration/           ★ 도입 영역: jigi_setup.py, connect.py (10 문서)
│  │  ├─ demo/                  관찰·시연 영역: runtime(정책 재생성·수동 실행·변조), console sink, 승인 창, Effects 툴
│  │  ├─ policy/                정책 모델·검증, tooljigi.toml 생성
│  │  ├─ tools/                 files, business(가짜 업무), traps + Workspace — tooljigi import 금지
│  │  ├─ observability/         이벤트 버스, 가리기 규칙
│  │  ├─ seed/                  작업 폴더 초기 파일(회의록.txt 등)
│  │  ├─ people.py, store.py    페르소나·principal 변환, SQLite
│  │  └─ paths.py, context.py   데이터 위치, 요청·호출 ID
│  ├─ src/playground_server/    데스크톱 전용
│  │  ├─ main.py                시작(토큰, READY, 표준입력 닫히면 종료)
│  │  ├─ app.py                 FastAPI 라우트·인증·이벤트 스트림
│  │  ├─ agent.py               LangChain 에이전트 (연결은 integration/connect.py)
│  │  ├─ tools/                 system, apps, notify, web (Windows 실제 구현)
│  │  ├─ settings.py            설정, keyring
│  │  └─ diagnostics.py         진단 로그, 문제 보고 묶음
│  ├─ tests/
│  ├─ playground-server.spec    PyInstaller (onedir)
│  └─ pyproject.toml
├─ .github/workflows/           CI, 릴리스
├─ README.md
└─ LICENSE
```

## 6. 기술 스택

| 영역 | 선택 | 이유 |
| --- | --- | --- |
| 앱 껍데기 | Tauri 2 | 작은 exe, 트레이·단축키·알림·sidecar·업데이터 내장 |
| 프런트엔드 | React + TypeScript + Vite + Tailwind CSS | 흔한 조합, AI 코딩 지원이 가장 좋음 |
| 콘솔 목록 | 최근 1,500줄만 그리고 프레임당 한 번 갱신 (v0.1). 느려지면 가상 스크롤(`react-virtuoso`) | 의존성 최소 |
| 서버 | Python 3.12, FastAPI + uvicorn | 타입 검증, 스트리밍 응답 |
| 에이전트 | LangChain v1 `create_agent` + `init_chat_model` | tooljigi LangChain 어댑터 그대로 시연, 여러 제공사 |
| tooljigi | `tooljigi[all,langchain]==1.0.0` 및 패밀리 고정 | |
| Windows 조작 | `psutil`, `pywinauto`, `mss`, `pywin32`, `win11toast`(알림), `pyttsx3`(음성) | |
| 키 보관 | `keyring` (Windows Credential Manager) | |
| 패키징 | PyInstaller onedir → Tauri sidecar, Tauri NSIS 설치본 + 포터블 zip | onedir이 onefile보다 시작이 빠르고 백신 오탐이 적다 |
