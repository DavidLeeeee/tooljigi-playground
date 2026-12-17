# tooljigi-playground

**[tooljigi](https://github.com/DavidLeeeee/tooljigi)가 AI의 툴 호출을 하나하나 판정하는 모습을 직접 봅니다.** AI 에이전트가 실제 툴(파일, 앱, 화면 캡처, 웹, 가짜 메일함·은행)로 내 PC에서 일하고, 호출마다 누가 요청했고 어느 게이트가 무엇을 왜 판정했는지 콘솔로 보여 주는 Windows 데스크톱 앱입니다.

[English](README.md)

![테스트 화면과 콘솔](docs/screenshot-test.png)

- **사람 다섯, 정책 하나.** 읽기만 하는 인턴, 쓰기까지 하는 사원, 삭제·송금(승인 필요)까지 하는 팀장, 감사자, 역할 없는 게스트. 사람을 바꿔 같은 질문을 해 보세요.
- **핵심은 콘솔.** 요청, 모델에 보인 툴, 툴 호출 제안, 게이트별 판정, 최종 판정, 툴 실행, 결과가 한 줄씩 남습니다. 줄을 누르면 내 코드가 받게 될 `Decision`과 `CallContext`가 그대로 보입니다.
- **해 볼 것.** 숨은 프롬프트 인젝션이 들어 있는 회의록, `169.254.169.254` 접속, 5천만 원 송금, 툴 설명 변조(tool-locker), 메모장 입력 중 비상정지, 감사 로그 한 줄 고친 뒤 검증.
- **진짜로 나가는 것은 없습니다.** 메일은 가짜 보낸편지함, 송금은 가짜 은행, 파일은 데모 폴더 하나 안에서만. API 키는 Windows 자격 증명 관리자에만 있고 로그에 남지 않습니다.

## tooljigi를 붙이는 곳

이 앱은 tooljigi를 권장하는 방식 그대로 씁니다. 세 곳에만, 흩어지지 않게.

| | 파일 | 내용 |
| --- | --- | --- |
| ① | `tooljigi.toml` (권한관리 화면이 만듦) | 규칙: 역할, 인자 제한, 예산, 승인, 감사 로그 |
| ② | [`server/src/playground_core/integration/jigi_setup.py`](server/src/playground_core/integration/jigi_setup.py) | `Jigi` 만들기: 게이트, 감사 로그, 호출자 읽는 법 |
| ③ | [`server/src/playground_core/integration/connect.py`](server/src/playground_core/integration/connect.py) | 툴이 실행되는 길목 한 줄(`JigiMiddleware`는 맨 끝)과 호출자 지정 |

`tools/`의 툴은 평범한 함수이고 tooljigi를 import하지 않습니다. 모든 호출이 지나가는 길목 한 곳에서 검사합니다. 권한관리 화면의 "tooljigi.toml 보기"에서 내 프로젝트에 바로 쓸 수 있는 설정 파일을 복사할 수 있습니다.

## 저장소

```
AI-Docs/   설계 문서
server/    Python: API, 에이전트(LangChain), 툴, tooljigi 게이트, 로그
app/       Tauri 2(Rust) + React: 창, 트레이, 비상정지 단축키, 알림
```

## 소스에서 실행

Python 3.12와 [uv](https://docs.astral.sh/uv/), Node.js 22가 필요합니다. 데스크톱 창에는 Rust와 WebView2(Windows 11 기본 포함)도 필요합니다.

서버 + 브라우저 화면 (가장 빠름):

```
uv --directory server sync
uv --directory server run playground-server --dev
```

```
npm --prefix app install
npm --prefix app run dev
```

http://127.0.0.1:1420 을 엽니다. 개발 서버는 127.0.0.1:8765, 토큰 `dev-token`입니다.

데스크톱 앱 (서버를 `uv run`으로 직접 띄움):

```
npm --prefix app install
npm --prefix app run tauri dev
```

테스트:

```
uv --directory server run pytest -q
npm --prefix app run typecheck
```

## 설치 파일 만들기

`v*` 태그를 올리면 Release 워크플로가 Windows에서 PyInstaller 서버와 NSIS 설치 파일을 만들고, 설치 파일(`tooljigi-playground_<버전>_x64-setup.exe`)을 붙인 GitHub Release를 올립니다. 로컬에서는:

```
uv --directory server run --with pyinstaller pyinstaller playground-server.spec --noconfirm
npm --prefix app run tauri build -- --config src-tauri/tauri.release.conf.json
```

## 보안

- 서버는 127.0.0.1의 임의 포트에만 열고, 앱이 표준입력으로 넘긴 토큰이 있어야 응답합니다. 다른 출처의 요청은 거부합니다.
- API 키는 `keyring`(Windows 자격 증명 관리자)에 저장하고 화면에는 앞 4자리만 보입니다. 로그, 콘솔, 문제 보고 묶음은 민감값을 가립니다.
- 툴도 스스로 범위를 제한합니다(이중 방어): 경로는 데모 폴더 안, `fetch_url`은 리다이렉트마다 재검사하고 사설 주소를 거부, 입력·닫기는 Playground가 연 앱에만.

## 상태

0.1: Windows 데스크톱. 브라우저에서 도는 경량 웹판(Pyodide)은 계획 중입니다([AI-Docs/11-web.md](AI-Docs/11-web.md)).

## 라이선스

[Apache-2.0](LICENSE)
