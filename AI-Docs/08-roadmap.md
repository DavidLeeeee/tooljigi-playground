# 08. 개발 순서, 테스트, 배포

## 1. 마일스톤

각 단계가 끝나면 **실행해서 눈으로 확인할 수 있는 상태**여야 한다.

### 준비 (코드 작성 전)
- [ ] GitHub 저장소 `tooljigi-playground` 생성, LICENSE(MIT), `.gitignore`, 브랜치 규칙(tooljigi 런북과 동일)
- [ ] Windows 개발 환경: Rust(rustup, MSVC 빌드 도구 + Windows SDK), WebView2, Node.js LTS, uv + Python 3.12, Tauri CLI
- [ ] 테스트용 AI API 키 1개(한도 낮춘 별도 키)

### M0. 뼈대 (실행되는 빈 앱)
- [ ] `app/` Tauri 2 + React + TS + Tailwind 초기화, 사이드바·상단 바·빈 화면 6개
- [ ] `server/` uv 프로젝트, FastAPI `/api/health`, 시작 토큰·포트 전달(`READY port=`), 표준입력 닫히면 종료
- [ ] Tauri가 개발 모드에서 `uv run` 서버를, 배포 모드에서 sidecar exe를 띄움
- [ ] 화면에 서버 버전 표시

### M1. tooljigi 코어 + 콘솔
- [ ] SQLite 스키마, 초기 데이터(페르소나 5명, 역할, 툴 설정)
- [ ] DB → `tooljigi.toml` 생성기 + `Jigi` 생성/재생성
- [ ] 툴: A(시스템), B(파일) + 작업 폴더 초기 파일
- [ ] 이벤트 버스, 이벤트 스트림, 콘솔 sink(trail 펼치기), 민감값 가리기
- [ ] 검은 콘솔 컴포넌트(가상 스크롤, 색, 트리, 필터, 상세 패널)
- [ ] 수동 실행 패널 → 판정이 콘솔에 보임
- [ ] 사람관리, 권한관리(표 편집, toml 보기)

### M2. AI 에이전트 + 승인
- [ ] 설정: 제공사·모델·API 키(keyring), 키 확인
- [ ] LangChain 단일 턴 에이전트, `JigiMiddleware`, 툴 호출 한도, 콜백 → AGENT 이벤트
- [ ] 테스트 화면: 사람 전환, 예시 질문, 답변 카드, 툴 호출 칩
- [ ] tool-approve + 승인 창 + Windows 알림, 재검사 표시

### M3. 툴 완성 + 시연 장치
- [ ] 툴: C(앱 조작), D(웹), E(가짜 업무, 가짜 보낸편지함·은행 화면), F(함정)
- [ ] 사용자 정의 게이트 2개(송금, AI 표시) + 소스 보기
- [ ] Tooljigi Effects 9개
- [ ] tool-locker: lock 생성, 정의 변조/복구/갱신
- [ ] 프롬프트 인젝션 파일 시연, 인젝션 방어 문장 끄기 옵션

### M4. 로그 + 비상정지
- [ ] tool-logger 감사 로그(날짜 회전, HMAC 키 keyring), 감사 로그 화면, 무결성 검증, 변조 체험
- [ ] 진단 로그 화면, 문제 보고 묶음
- [ ] 킬 스위치: 상단 버튼, 트레이 메뉴, 전역 단축키, STOP 파일 직접 생성 대비책

### M5. 배포 (데스크탑 v0.1.0)
- [ ] PyInstaller onedir 빌드 → Tauri sidecar로 포함
- [ ] Tauri NSIS 설치본 + 포터블 zip
- [ ] GitHub Actions(windows-latest): 서버 테스트 → 서버 빌드 → 앱 빌드 → 태그 `v*`에서 Release 업로드
- [ ] README(스크린샷, 시연 순서), 첫 실행 안내(작업 폴더, SmartScreen 경고 설명)

### M6. 웹 체험판 (11 문서)
- [ ] 패밀리 1.0.1: tool-logger 잠금 없는 환경, tool-budget `sqlite3` 지연 import (10 문서 I2, I3)
- [ ] `PlaygroundClient` Pyodide 구현(Web Worker), 가상 작업 폴더·가짜 앱 화면
- [ ] 가벼운 에이전트 루프(브라우저 → 제공사 직접 호출) + `jigi.execute`
- [ ] CSP·직접 호스팅, GitHub Pages 배포, 데스크탑판 다운로드 안내

## 2. 테스트

| 대상 | 방법 |
| --- | --- |
| 권한표 | **tool-policy-test**로 03 문서 권한표 전체를 케이스 파일로 고정(사람 × 툴 → allow/ask/deny). 정책 생성기가 바뀌면 바로 걸린다 |
| 정책 생성기 | DB → toml 결과 스냅샷 테스트, 생성된 toml로 `Jigi` 생성 성공 |
| 툴 범위 제한 | 작업 폴더 탈출(`..`, 절대경로, `\\?\`, 심볼릭 링크), 실행 파일 쓰기, Playground가 안 연 앱 닫기 등 → `ToolScopeError` |
| 시연 시나리오 | 가짜 모델(LangChain `GenericFakeChatModel`)로 정해진 툴 호출을 재생: 인젝션 시나리오에서 `delete_file` 거부·`send_email` 외부 주소 거부, 킬 스위치, 승인 후 재검사, modify 표시 |
| 로그 | 콘솔·감사 로그·진단 묶음에 API 키·이메일 원문이 없는지 검사(테스트용 가짜 키로) |
| API | 토큰 없는 요청 401, 다른 Origin 거부 |
| 영역 구분 | `tools/`가 tooljigi를 import하지 않는지, `integration/`이 파일 2개를 넘지 않는지 검사(10 문서) |
| core 순수성 | `playground_core`가 FastAPI·Windows·LangChain을 import하지 않는지 검사 |
| 앱 | 수동 확인 체크리스트(README) — 첫 버전은 UI 자동 테스트 없음 |

Windows 전용 툴(pywinauto 등)은 CI의 windows-latest에서만 실제 실행 테스트, Linux에서는 건너뛴다.

## 3. 배포

- 버전: 앱 `0.1.0`부터. tooljigi 패밀리 버전은 앱 정보 화면과 Release 노트에 표시.
- 코드 서명: 첫 버전은 서명 없이 배포하고, README에 "Windows SmartScreen 경고 → 추가 정보 → 실행" 안내. 사용자가 늘면 서명 인증서 검토.
- 업데이트: Tauri updater는 서명 키가 필요하므로 v0.2 이후 검토. 첫 버전은 Release에서 새 버전을 받는 방식.
- 백신 오탐 대비: PyInstaller onedir 사용, UPX 압축 끄기.
