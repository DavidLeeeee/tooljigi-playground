# 11. 웹 체험판 (데스크탑 다음 단계)

데스크탑판(M0~M5) 다음에 만든다. 목적: 설치 없이 링크 하나로 tooljigi를 체험 → 마음에 들면 데스크탑판으로.

## 1. 방식: 서버 없이 브라우저 안에서 Python 실행 (Pyodide)

- tooljigi 패밀리는 순수 Python·런타임 의존성 0개라 Pyodide(WebAssembly Python)에서 그대로 돈다. 2026-12-16 확인: Pyodide 0.27(Python 3.12.7)에서 RBAC·args(경로 탈출·SSRF 차단)·budget(반복 감지)·승인·목록 필터 모두 데스크탑과 같은 판정.
- 필요한 라이브러리 수정(10 문서 I2, I3): tool-logger 잠금 없는 환경 지원, tool-budget `sqlite3` 지연 import → 패밀리 1.0.1.
- 정적 사이트(GitHub Pages). 운영 서버·비용 없음.

## 2. API 키

- 브라우저 → AI 제공사로 **직접** 호출. 우리 서버를 거치지 않는다(서버가 없다). 제공사별 브라우저 호출 조건(Anthropic `anthropic-dangerous-direct-browser-access` 헤더 등)은 구현 시 확인.
- 기본은 메모리에만 보관(탭을 닫으면 삭제). "이 브라우저에 기억" 선택 시 `sessionStorage`.
- 외부 스크립트 0개: Pyodide·글꼴까지 직접 호스팅. CSP `script-src 'self'`, `connect-src`는 AI 제공사 도메인만.
- 안내: "체험용으로 한도를 낮춘 별도 키 권장", "브라우저 확장 프로그램은 페이지 내용을 볼 수 있음".
- 우리 서버가 키를 받아 대신 호출하는 방식은 쓰지 않는다(키가 남의 서버를 지나감, 비용, 악용 대응).
- 키 없이도: 수동 실행 패널 + Tooljigi Effects 툴로 판정·콘솔·로그 전부 체험 가능.

## 3. 데스크탑과의 차이

| | 웹 | 데스크탑 |
| --- | --- | --- |
| 작업 폴더 | 메모리 안의 가상 폴더(새로고침 시 초기화, 선택적으로 IndexedDB 저장) | 실제 폴더 |
| 앱 조작 | 화면 안의 가짜 메모장·계산기 | 실제 앱 |
| 웹 요청 | 가짜(브라우저 CORS 제약) — SSRF 차단 판정은 그대로 보임 | 실제 |
| 에이전트 | 직접 만든 가벼운 루프 + `jigi.execute` | LangChain + `JigiMiddleware` |
| 감사 로그 | 메모리/IndexedDB + 무결성 검증 | 파일 |
| 판정·콘솔·권한·사람·로그 화면 | 동일 | 동일 |

## 4. 데스크탑을 만들 때 미리 지킬 것

웹판에서 다시 쓰려면 데스크탑 단계부터:

1. **`playground_core`는 순수 Python**: FastAPI, Windows 라이브러리, LangChain을 모듈 맨 위에서 import하지 않는다(`connect.py`의 LangChain 어댑터는 함수 안에서만). 정책 생성, 도입 영역(`integration/`), 관찰·시연 영역(`demo/`), 페르소나, 이벤트 버스, 가짜 업무 툴, Effects 툴, 가리기 규칙이 여기에 있다.
2. **툴은 "구현"을 바꿔 끼울 수 있게**: 작업 폴더는 `Workspace` 인터페이스(실제 폴더 / 가상 폴더), 앱 조작은 `AppController` 인터페이스(실제 / 가짜 화면).
3. **화면의 서버 호출은 인터페이스 하나**(`PlaygroundClient`): 데스크탑은 HTTP 구현, 웹은 Pyodide Web Worker 구현.
4. 화면 문자열·색·컴포넌트는 Tauri 전용 API에 직접 묶지 않는다(트레이·단축키·알림은 `platform/` 한 곳에 모은다).
