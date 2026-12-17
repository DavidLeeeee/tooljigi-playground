# tooljigi-playground 설계 문서

tooljigi 라이브러리 세트(https://github.com/DavidLeeeee/tooljigi)의 효과를 **직접 체험하고, 동작 과정을 로그로 확인하는** Windows 데스크탑 앱.
사람(역할)을 바꿔 가며 AI에게 일을 시키면, AI가 부르는 툴 호출 하나하나가 tooljigi를 거쳐 허용·거부·승인되는 과정이 콘솔과 로그에 그대로 보인다.

- 대상: tooljigi를 도입하려는 개발자, 라이브러리 작성자 본인(검증·시연용)
- 형태: GitHub Release로 배포하는 Windows exe (Tauri 앱 + Python 서버 sidecar)
- 저장소 이름: `tooljigi-playground`

## 문서 목록

| 파일 | 내용 |
| --- | --- |
| [00-README.md](00-README.md) | 개요, 확정된 결정, AI 작업 규칙, 용어 |
| [01-architecture.md](01-architecture.md) | 전체 구조, 프로세스·통신, 보안, 폴더 구조, 기술 스택 |
| [02-tools.md](02-tools.md) | 툴 목록(일반 15개 + Tooljigi Effects 9개), 툴별 명세, 시연 장치 |
| [03-policy-and-personas.md](03-policy-and-personas.md) | 페르소나 5명, 권한표, 게이트 구성, 기본 정책(tooljigi.toml) |
| [04-agent.md](04-agent.md) | 단일 턴 AI 에이전트, 모델·API 키, 승인 흐름 |
| [05-observability.md](05-observability.md) | 콘솔, 감사 로그, 진단 로그, 이벤트 형식, 민감값 가리기 |
| [06-ui.md](06-ui.md) | 화면 구성, 디자인 시스템(흰 톤 + 검은 터미널) |
| [07-api.md](07-api.md) | Python 서버 HTTP API와 이벤트 스트림 |
| [08-roadmap.md](08-roadmap.md) | 개발 순서(마일스톤), 테스트, 빌드·배포 |
| [09-decisions.md](09-decisions.md) | 결정 기록과 아직 열린 질문 |
| [10-tooljigi-integration.md](10-tooljigi-integration.md) | Playground가 보여 줄 메시지: 직관적이고 흩어지지 않는 tooljigi 사용(도입 영역 / 툴 영역 / 관찰·시연 영역), README 문구 초안, 라이브러리 개선 후보 |
| [11-web.md](11-web.md) | 데스크탑 다음 단계: 서버 없는 웹 체험판(Pyodide) |

## Playground가 보여 줄 메시지

**tooljigi는 직관적이고 흩어지지 않게 쓴다.** 규칙은 `tooljigi.toml`, `Jigi`는 세팅 파일 하나, 연결은 한 줄. 툴 코드는 그대로.
Playground에는 관찰·시연 기능이 많아 tooljigi API를 여러 곳에서 쓰지만, 이것은 **도입 영역**과 폴더로 분리해 "실제 도입에 필요한 건 이만큼"이 보이게 한다. 자세히는 [10-tooljigi-integration.md](10-tooljigi-integration.md).

## 확정된 결정 (2026-12-16)

0. **데스크탑판을 먼저**, 그다음 **경량 웹 체험판**(11 문서). 데스크탑 코드도 웹에서 다시 쓸 수 있게 `playground_core`를 순수 Python으로 분리한다.
1. 이름은 **tooljigi-playground**.
2. 껍데기는 **Tauri 2 (Rust)**: 화면, 트레이, 전역 단축키(킬 스위치), 알림, Python 서버 관리.
3. **툴과 모든 데이터는 Python 서버**가 가진다. tooljigi가 Python 라이브러리이고, 툴 본체가 tooljigi로 감싼 Python 함수여야 "거부되면 실행 0회"가 보장되기 때문.
4. AI 채팅은 **단일 턴**(질문 1개 → 답 1개, 대화 이력 없음). 한 턴 안에서 AI는 **툴을 여러 번** 부를 수 있다(기본 최대 10회).
5. AI는 체험자가 입력한 **본인 API 키**로 동작한다. 키는 Windows 자격 증명 관리자에 보관.
6. 컴퓨터를 **실제로 조작**하되, 위험도별 범위 제한으로 `demo-workspace` 폴더와 Playground가 연 프로그램 밖은 건드리지 않는다. 임의 명령 실행·시스템 종료·레지스트리 툴은 만들지 않는다.
7. tooljigi 자신을 들여다보는 **Tooljigi Effects** 툴을 둔다(내 권한, 미리 판정, 거부 사유 등). 이 툴들도 tooljigi의 통제를 받는다.
8. **로그가 최우선 기능**: 실시간 콘솔, 감사 로그(변조 검사), 진단 로그(문제 보고 묶음).
9. 디자인: **흰 톤** 기본, **콘솔·로그만 검은 터미널** 스타일.

## AI 작업 규칙 (이 저장소에서 코드를 쓰는 AI에게)

0. **툴 파일(`tools/`)에는 tooljigi 코드를 넣지 않는다** — 통제는 툴로 가는 길목(`JigiMiddleware`) 한 줄이 맡으므로 툴은 몰라도 전부 통제된다. 실제 도입에 해당하는 코드는 `playground_core/integration/`(파일 2개)에만, Playground 전용 관찰·시연 코드는 `playground_core/demo/`에만 둔다. 권한 변경은 `tooljigi.toml`에서. (10 문서)
1. **툴은 Python 서버에만** 만든다. Rust/프런트엔드에서 컴퓨터를 조작하는 기능을 만들지 않는다(킬 스위치 파일 생성, 창·트레이 조작 같은 앱 자체 기능은 예외).
2. 모든 툴 실행은 **tooljigi 집행 경로**(LangChain `JigiMiddleware` 또는 `jigi.execute`)를 거친다. 툴 함수를 직접 부르는 API를 만들지 않는다. `check()`는 판정만 하므로 실행 경로에 쓰지 않는다.
3. 툴 함수 **안에도** 범위 제한을 둔다(작업 폴더 밖 경로 거부 등). 정책 설정이 잘못돼도 안전해야 한다.
4. 로그·콘솔·에러 메시지에 **API 키, 토큰, 개인정보 원문을 남기지 않는다**(05 문서의 가리기 규칙).
5. 서버는 `127.0.0.1`에만 열고, 시작 토큰이 없는 요청은 거부한다.
6. tooljigi 패밀리는 **정확한 버전으로 고정**한다(`tooljigi==1.0.0` 등). 판정 동작이 버전마다 다를 수 있다.
7. 문서와 다르게 구현해야 하면, 먼저 `09-decisions.md`에 이유를 적는다.
8. `playground_core`는 FastAPI·Windows 라이브러리·LangChain을 import하지 않는다(웹판에서 재사용).
9. tooljigi를 쓰다 불편한 점은 우회 코드를 쌓지 말고 10 문서 "개선 후보" 표에 적는다.

## 용어

| 용어 | 뜻 |
| --- | --- |
| 페르소나 | 미리 만든 체험용 사람(김인턴 등). tooljigi의 principal(호출자)이 된다 |
| 게이트 | 툴 호출을 판정하는 tooljigi 부품(RBAC, args, budget, approve, locker) |
| 판정(verdict) | allow / deny / ask(승인 필요) / modify(인자 변경) |
| trail | 한 호출에 대해 각 게이트가 낸 판정 목록 |
| 요청(request) | 사용자 메시지 1개. ID `r12` |
| 호출(call) | 한 요청 안의 툴 호출 1개. ID `r12.3` |
| 작업 폴더 | `%USERPROFILE%\Documents\tooljigi-playground\demo-workspace`. 파일 툴이 다루는 유일한 폴더 |
