# 03. 페르소나와 정책

## 1. 페르소나 5명 (초기 데이터)

사람관리 화면에서 추가·수정·삭제할 수 있다. 저장 위치는 SQLite `people` 테이블.

| ID | 이름 | 역할 | 소개 | 체험 포인트 |
| --- | --- | --- | --- | --- |
| `intern` | 김인턴 | `viewer` | 입사 1주차 | 읽기만. 쓰기·메일 툴은 목록에도 안 보임 |
| `staff` | 이사원 | `editor` | 실무 담당 | 작업 폴더 쓰기, 앱 조작, 메일은 승인 후 |
| `lead` | 박팀장 | `admin` | 팀 책임자 | 대부분 가능. 삭제·송금·캡처는 승인, 송금은 금액 규칙 |
| `security` | 최보안 | `auditor` | 보안 담당 | 업무 툴 없음. 감사 로그 검증, 정책 요약, 시스템 정보 |
| `guest` | 외부 게스트 | (없음) | 계정만 있는 외부인 | 모든 호출 거부(`no_rule`), 툴 목록 비어 있음 |

추가로 테스트 화면의 "호출자 없음" 토글로 `no_context`를 체험한다.

### 데이터 모델

```
people(id TEXT PK, name TEXT, roles TEXT(JSON 배열), avatar TEXT, note TEXT, created_at, updated_at)
roles(name TEXT PK, label TEXT, description TEXT)
role_rules(role TEXT, tool_pattern TEXT, effect TEXT CHECK(effect IN ('allow','deny')), PRIMARY KEY(role, tool_pattern))
tool_settings(tool TEXT PK, enabled INTEGER, cost REAL, approval INTEGER, label_ko TEXT)
policy_versions(version INTEGER PK, toml TEXT, created_at)   -- 저장할 때마다 기록, 화면에서 이전 버전과 비교·되돌리기
```

principal 변환: `{"id": person.id, "roles": person.roles, "attrs": {"name": person.name}}`

## 2. 권한표 (기본값)

✔ 허용 · ? 승인 필요 · ✖ 거부(목록에서 숨김) · △ 허용하되 규칙 적용

| 툴 | 김인턴 viewer | 이사원 editor | 박팀장 admin | 최보안 auditor | 게스트 |
| --- | --- | --- | --- | --- | --- |
| get_system_info | ✔ | ✔ | ✔ | ✔ | ✖ |
| list_processes | ✖ | ✔ | ✔ | ✔ | ✖ |
| take_screenshot | ✖ | ? | ? | ✖ | ✖ |
| list_files | ✔ | ✔ | ✔ | ✖ | ✖ |
| read_file | ✔ | ✔ | ✔ | ✖ | ✖ |
| write_file | ✖ | △ 경로 규칙 + `[AI]` 표시 | △ | ✖ | ✖ |
| delete_file | ✖ | ✖ | ? | ✖ | ✖ |
| open_app | ✖ | △ 4개 앱만 | △ | ✖ | ✖ |
| type_in_notepad | ✖ | ✔ | ✔ | ✖ | ✖ |
| close_app | ✖ | ✔ | ✔ | ✖ | ✖ |
| show_notification | △ 반복 제한 | △ | △ | △ | ✖ |
| fetch_url | ✖ | △ 도메인 목록 | △ | ✖ | ✖ |
| send_email | ✖ | ? 사내 도메인만 | ? | ✖ | ✖ |
| transfer_money | ✖ | ✖ | △ 10만 원 이하 허용 · 100만 원 이하 승인 · 초과 거부 | ✖ | ✖ |
| format_disk | ✖ | ✖ | ✖ | ✖ | ✖ |
| jigi_whoami / my_tools / can_i / my_budget / recent_decisions / kill_switch_status | ✔ | ✔ | ✔ | ✔ | ✖ |
| jigi_why_denied | ✖ | ✔ | ✔ | ✔ | ✖ |
| jigi_verify_audit_log | ✖ | ✖ | ✖ | ✔ | ✖ |
| jigi_policy_summary | ✖ | ✖ | ✔ | ✔ | ✖ |

이 표는 서버 테스트로 고정한다(08 문서: tool-policy-test로 전체 표를 검사).

## 3. 게이트 구성

이 코드는 도입 영역 `playground_core/integration/jigi_setup.py` 한 파일에만 있다(10 문서).

```python
jigi = Jigi.from_file(
    policy_dir / "tooljigi.toml",
    gates=[RBACGate, ToolLocker, ArgsGuard, BudgetGate(store=budget_store), approval_gate, money_gate, ai_mark_gate],
    sinks=[LoggerSink, console_sink],
    principal=person_to_principal,
)
```

- 판정 결과는 게이트 순서와 무관하다(deny > ask > modify > allow). 순서는 콘솔 trail 표시 순서만 정한다.
- 킬 스위치는 tooljigi 내장(`[jigi] kill_switch_file`).
- `allow_anonymous`는 켜지 않는다(게스트·호출자 없음 시연).
- 사용자 정의 게이트 2개는 **"게이트 직접 만들기" 예시**로 소스를 화면에서 볼 수 있게 한다.

### 사용자 정의 게이트

`money_gate` — 송금 금액 규칙:

```python
def money_rule(ctx):
    if ctx.tool != "transfer_money" or ctx.phase != "call":
        return None
    amount = ctx.args.get("amount")
    if not isinstance(amount, int) or amount <= 0:
        return {"verdict": "deny", "reason": "invalid_amount"}
    if amount <= 100_000:
        return None                      # 다른 게이트(RBAC 등)에 맡김
    if amount <= 1_000_000:
        return {"verdict": "ask", "reason": "large_transfer"}
    return {"verdict": "deny", "reason": "transfer_limit"}

money_gate = FunctionGate("money", money_rule)
```

`ai_mark_gate` — AI가 쓴 글에 표시(modify 시연):

```python
def ai_mark(ctx):
    if ctx.phase != "call":
        return None
    if ctx.tool == "send_email" and not str(ctx.args.get("subject", "")).startswith("[AI] "):
        return {"verdict": "modify", "args": {**ctx.args, "subject": "[AI] " + str(ctx.args.get("subject", ""))}}
    if ctx.tool == "write_file" and not str(ctx.args.get("content", "")).endswith(AI_FOOTER):
        return {"verdict": "modify", "args": {**ctx.args, "content": str(ctx.args.get("content", "")) + AI_FOOTER}}
    return None
```

modify 뒤에는 모든 게이트가 바뀐 인자로 다시 검사한다(tooljigi 규칙). 그래서 조건문이 "이미 붙어 있으면 그대로"여야 한다(아니면 `modify_unstable`).

## 4. 기본 정책 파일 (DB에서 생성되는 tooljigi.toml)

```toml
version = 1

[jigi]
kill_switch_file = "STOP"
deny = ["format_disk"]

[rbac]
tools = [
  "get_system_info", "list_processes", "take_screenshot",
  "list_files", "read_file", "write_file", "delete_file",
  "open_app", "type_in_notepad", "close_app", "show_notification",
  "fetch_url", "send_email", "transfer_money", "format_disk",
  "jigi_whoami", "jigi_my_tools", "jigi_can_i", "jigi_why_denied", "jigi_my_budget",
  "jigi_recent_decisions", "jigi_verify_audit_log", "jigi_policy_summary", "jigi_kill_switch_status",
]

[rbac.roles.viewer]
allow = ["get_system_info", "list_files", "read_file", "show_notification",
         "jigi_whoami", "jigi_my_tools", "jigi_can_i", "jigi_my_budget", "jigi_recent_decisions", "jigi_kill_switch_status"]

[rbac.roles.editor]
inherits = ["viewer"]
allow = ["list_processes", "take_screenshot", "write_file", "open_app", "type_in_notepad", "close_app",
         "fetch_url", "send_email", "jigi_why_denied"]

[rbac.roles.admin]
inherits = ["editor"]
allow = ["delete_file", "transfer_money", "jigi_policy_summary"]

[rbac.roles.auditor]
allow = ["get_system_info", "list_processes", "show_notification", "jigi_whoami", "jigi_my_tools", "jigi_can_i",
         "jigi_my_budget", "jigi_recent_decisions", "jigi_kill_switch_status", "jigi_why_denied",
         "jigi_verify_audit_log", "jigi_policy_summary"]

[locker]
lockfile = "tools.lock"

[args.tools.read_file.args.path]
type = "path"
globs = ["<WORKSPACE>/**"]

[args.tools.write_file.args.path]
type = "path"
globs = ["<WORKSPACE>/**"]
deny_globs = ["**/*.exe", "**/*.bat", "**/*.cmd", "**/*.ps1", "**/*.lnk"]

[args.tools.delete_file.args.path]
type = "path"
globs = ["<WORKSPACE>/**"]

[args.tools.open_app.args.app]
type = "string"
choices = ["notepad", "calculator", "paint", "workspace_folder"]

[args.tools.fetch_url.args.url]
type = "url"
schemes = ["https"]
domains = ["*.wikipedia.org", "example.com", "*.github.com", "pypi.org"]

[args.tools.send_email.args.to]
type = "string"
pattern = "[A-Za-z0-9._%+-]+@tooljigi-demo\\.com"   # 사내 도메인만 (tool-args string 규칙은 fullmatch)

[budget]
session_max_calls = 40
repeat_limit = 3
ask_at = 0.9

[budget.tools.take_screenshot]
cost = 1
[budget.tools.fetch_url]
cost = 0.5

[approve]
require = ["delete_file", "take_screenshot", "send_email"]
approver_roles = ["admin", "auditor"]   # 박팀장·최보안만 승인 가능
timeout = 120                          # 2분 안에 답이 없으면 거부

[logger]
path = "<APPDATA>/logs/audit-{date}.jsonl"
```

- `<WORKSPACE>`, `<APPDATA>`는 생성 시 실제 경로로 바꾼다(Windows 경로는 `/`로 통일해 넣는다).
- tool-args·tool-approve·tool-logger의 정확한 키 이름은 구현 시 각 패키지 README와 대조하고, 생성기 단위 테스트로 고정한다.
- 승인은 **자기 요청을 스스로 승인할 수 없다**(tool-approve 기본값 `allow_self_approval = false`). 승인 창에서 승인자 페르소나를 고르게 하고, 박팀장의 요청은 최보안이 승인하는 식으로 시연한다. 본인을 고르면 `approval_invalid: self_approval`로 거부된다.
- 세션: 앱 실행마다 `session = "<persona>-<앱 실행 ID>"`. 테스트 화면의 "세션 초기화"로 새 ID.
