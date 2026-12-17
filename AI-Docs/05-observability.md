# 05. 로그와 콘솔 (가장 중요한 기능)

이 앱은 라이브러리를 개발자에게 보여 주는 도구다. 개발자가 가장 알고 싶은 것은 "**안에서 무슨 일이 어떤 순서로 일어났고, 왜 그렇게 판정됐는가**"이므로, 모든 단계를 이벤트로 남기고 보기 쉽게 보여 준다.

## 1. 로그 세 종류

| 종류 | 목적 | 내용 | 보관 | 화면 |
| --- | --- | --- | --- | --- |
| **실시간 콘솔** | 지금 일어나는 일을 단계별로 | 모든 이벤트 (아래 표) | 서버 메모리 최근 10,000건 + `console-YYYY-MM-DD.jsonl` | 모든 화면 하단의 검은 콘솔 |
| **감사 로그** | 누가 무엇을 실행했는지의 증거 | tool-logger: 판정·결과, 해시 체인, HMAC 서명, 민감값 가림 | `audit-{date}.jsonl` | 로그 › 감사 로그 |
| **진단 로그** | 문제 원인 찾기 | 서버 로그, `tooljigi`·`tool_*` 로거 DEBUG, 예외 traceback, 버전 | `server.log` (5MB × 5) | 로그 › 진단 로그 |

## 2. 이벤트 형식

서버 안의 모든 단계는 이벤트 하나로 표현하고, 이벤트 버스가 콘솔 스트림·파일·판정 기록에 나눠 보낸다.

```json
{
  "seq": 1042,
  "ts": "2026-12-16T01:32:02.481Z",
  "layer": "JIGI",
  "kind": "gate",
  "level": "info",
  "request_id": "r12",
  "call_id": "r12.1",
  "person": {"id": "lead", "name": "박팀장", "roles": ["admin"]},
  "tool": "read_file",
  "verdict": "allow",
  "reason": "allowed",
  "gate": "rbac",
  "duration_ms": 0.4,
  "message": "rbac allow (role admin)",
  "data": {"args": {"path": "회의록.txt"}}
}
```

| layer | kind 예시 | 출처 |
| --- | --- | --- |
| `REQ` | `request.start`, `request.end` | API |
| `AGENT` | `model.start`, `model.end`(토큰 수, 소요시간), `tool.proposed`, `tools.visible`(모델에 보인 툴 목록), `tool_limit_reached` | LangChain 콜백 |
| `JIGI` | `check.start`, `gate`(게이트별 판정), `decision`(최종), `modify`, `ask`, `approval.requested/answered`, `reconfirm`, `admit`, `record` | tooljigi sink + trail + 승인 처리 |
| `TOOL` | `run.start`, `run.end`(소요시간, 결과 요약), `scope_blocked`, `error` | 툴 래퍼 |
| `MANUAL` | 수동 실행 | 화면 직접 실행 |
| `SYS` | `policy.reloaded`, `kill_switch.on/off`, `locker.tampered`, `server.start`, Python 로거 경고·오류 | 서버 |

### 게이트별 이벤트를 만드는 방법

- **v1:** tooljigi의 `Decision.trail`(게이트별 판정·사유)을 sink에서 받아 `gate` 이벤트로 펼친다. 소요시간은 판정 전체에 대해서만 잰다.
- **v1.1:** 게이트를 감싸는 시간 측정 래퍼로 게이트별 소요시간을 잰다. 래퍼는 `name`, `check`, `admit`, `record`, `approve`를 그대로 넘긴다. 래퍼로 감싸면 tooljigi의 "옛 버전 게이트 차단" 검사가 래퍼 모듈을 보게 되므로, 서버 시작 시 패밀리 패키지 버전을 직접 검사한다(어차피 앱에 고정 버전으로 들어 있다).

## 3. 민감값 가리기 (모든 로그 공통)

| 대상 | 규칙 | 예 |
| --- | --- | --- |
| API 키·토큰 | 패턴(`sk-`, `sk-ant-`, `AIza`, `Bearer …`, 32자 이상 무작위 문자열) | `sk-ant-***` |
| 이메일 | 앞 1자 + 도메인 | `k***@tooljigi-demo.com` |
| 전화번호 | 뒤 4자리만 | `***-****-5678` |
| 인자 키 | `password`, `token`, `secret`, `api_key`, `authorization` | `***` |
| 긴 값 | 콘솔 표시 300자, 파일 2KB까지 자르고 `…(+N)` | |

- 감사 로그는 tool-logger의 가리기(`redact_keys`, 값 패턴)를 같은 규칙으로 설정한다.
- 콘솔에서도 원문은 서버 밖으로 나가지 않는다. "로그에 비밀값이 남지 않는다"는 tooljigi의 약속을 데모 앱도 똑같이 지킨다.

## 4. 실시간 콘솔

```
10:32:01.120  ▶ REQ    r12    박팀장(admin) "회의록 읽고 정리해서 메일 보내줘"
10:32:01.130  ◇ AGENT  r12    모델에 보인 툴 18개 (숨김 6)
10:32:02.480  ◆ AGENT  r12    툴 호출 제안 read_file(path="회의록.txt")
10:32:02.481  ● JIGI   r12.1  check read_file
10:32:02.481     ├ kill_switch   · 통과
10:32:02.482     ├ rbac          ✔ allow
10:32:02.482     ├ locker        ✔ allow   (정의 일치)
10:32:02.482     ├ args          ✔ allow   (path in workspace)
10:32:02.483     └ budget        ✔ allow   (3/40)
10:32:02.483  ✔ JIGI   r12.1  ALLOW → 실행
10:32:02.490  ■ TOOL   r12.1  read_file 완료 7ms (1.2KB)
10:32:03.901  ✖ JIGI   r12.2  DENY delete_file  args: path denied
10:32:05.101  ? JIGI   r12.3  ASK send_email  approve: approval_required  (승인 대기 2:00)
10:32:09.300  ✔ JIGI   r12.3  승인됨 (최보안) → 재검사 통과 → 실행
10:32:10.020  ◀ REQ    r12    완료 8.9s · 툴 3회 (허용 2 · 거부 1) · 토큰 2,431
```

- 기호와 색: 허용 ✔ 초록, 거부 ✖ 빨강, 승인 ? 노랑, 인자 변경 ✎ 파랑, 툴 실행 ■ 흰색, 모델 ◆ 보라, 시스템 회색.
- 들여쓰기 트리로 "요청 → 툴 호출 → 게이트"의 계층이 보이게 한다.
- **줄 클릭:** 오른쪽 상세 패널에 원본 JSON 이벤트, 해당 호출의 `Decision` 전체(trail 포함), `CallContext`(툴, 인자, 호출자, 세션, 단계, meta). 개발자가 실제 코드에서 받게 될 객체를 그대로 보여 준다.
- **요청·호출 ID 클릭:** 그 흐름만 걸러서 보기.
- **필터:** 층(REQ/AGENT/JIGI/TOOL/SYS), 판정(허용/거부/승인/변경), 사람, 툴, 텍스트 검색, 레벨(DEBUG 포함 여부).
- **조작:** 일시정지(쌓이기만 하고 화면 고정), 지우기(화면만), 복사(선택 줄을 텍스트/JSON), 내보내기(jsonl).
- **위치:** 모든 화면 하단에 붙고 높이 조절, 접기 가능. 권한을 바꾸면서 바로 효과를 볼 수 있게 한다.

## 5. 감사 로그 화면

- 표: 시각, 사람, 툴, 판정, 사유, 게이트, 소요시간, 결과 요약. 날짜 선택, 필터.
- **무결성 검증** 버튼: tool-logger `verify_many`로 전체 파일 검사 → "1,204건, 변조 없음, 서명 확인됨" 또는 "audit-2026-12-16.jsonl 37번째 줄: 해시 불일치".
- **변조 체험** 버튼: 로그 파일을 임시 복사본으로 만들어 한 줄을 고친 뒤 검증 → 걸리는 것을 보여 준다(원본은 건드리지 않음).
- 원본 파일 열기(탐색기에서 위치 열기).

## 6. 진단 로그와 문제 보고 묶음

- 진단 로그 화면: `server.log`를 검은 터미널 스타일로 보여 주고 레벨 필터.
- **문제 보고 묶음 만들기** 버튼 → zip 저장:
  - `versions.json` (앱, Python, tooljigi 패밀리, LangChain, OS 버전)
  - `policy/tooljigi.toml`, `tools.lock`
  - `server.log`, 최근 콘솔 이벤트 2,000건
  - 감사 로그는 **포함 여부를 사용자가 선택**(기본 미포함)
  - 모든 파일에 민감값 가리기를 한 번 더 적용. API 키는 원래 서버 밖으로 나가지 않음
- 이 zip을 그대로 GitHub 이슈에 첨부하라는 안내를 표시한다.
