# 10. tooljigi 도입 모습 보여 주기

이 문서는 구현 규칙이라기보다 **Playground가 보여 줘야 할 메시지**를 정한다.

> tooljigi는 **직관적이고, 여기저기 흩어지지 않게** 쓴다.
> 설정 파일 하나에 규칙을 적고, 세팅 파일 하나에서 `Jigi`를 만들고, 에이전트(또는 툴)에 한 줄로 붙인다. 툴 코드는 바꾸지 않는다.

Playground의 코드와 화면은 이 메시지를 증명하는 견본이다. 이 메시지는 tooljigi README에 "Where tooljigi goes: three places" 절로 반영했다(2026-12-16). Playground README에도 5절 초안을 옮긴다.

## 1. Playground 코드는 두 영역으로 나뉜다

Playground에는 실제 개발자에게는 필요 없는 **관찰·시연 기능**(콘솔, 승인 창, Effects 툴, 정책 편집기, 변조 버튼)이 많다. 이 기능들은 tooljigi를 더 깊이 들여다봐야 해서 tooljigi API를 여러 곳에서 쓴다. 이걸 섞어 두면 "tooljigi는 여기저기 세팅해야 하는구나"로 보인다. 그래서 두 영역을 폴더로 분리하고, 그 분리 자체를 보여 준다.

| 영역 | 폴더 | 내용 | tooljigi 사용 |
| --- | --- | --- | --- |
| **도입 영역** — 실제 개발자가 쓰는 부분 | `playground_core/integration/` + `tooljigi.toml` | 설정, `Jigi` 생성, 사용자 정의 게이트, 에이전트 연결, 호출자 지정 | **여기가 전부**: 설정 1 + 세팅 1 + 연결 1줄 |
| **툴 영역** | `playground_core/tools/`, `playground_server/tools/` | 툴 함수 | **코드에는 없음, 통제는 받음.** 모든 툴 호출은 ③ 연결 한 줄(`JigiMiddleware`)을 지나야 실행되므로, 툴 파일에 tooljigi 코드를 넣지 않아도 전부 통제된다 |
| **관찰·시연 영역** — Playground 전용 | `playground_core/demo/` | 콘솔 sink, 판정 기록, 승인 창 연결, Effects 툴, 정책 편집·재생성, locker 변조, 킬 스위치 토글, 감사 로그 검증 | 자유롭게 사용. 각 파일 맨 위에 "실제 도입에는 필요 없음, 시연·관찰용" 주석 |

- 이 구분은 테스트로 지킨다: `tools/` 아래 파일이 tooljigi·`tool_*`를 import하면 실패. `integration/`은 파일 2개(`jigi_setup.py`, `connect.py`)를 넘지 않는다.
- 화면에서도 구분한다: 권한관리의 "내 프로젝트에 적용하기" 패널에는 **도입 영역 코드만** 보여 준다.

## 2. 도입 영역의 모습

### 툴은 어떻게 통제되나: 툴 안이 아니라 "툴로 가는 길목"에서

```
모델: "delete_file 불러 줘"
   │
   ▼
③ JigiMiddleware  ←── ① tooljigi.toml 규칙, ② jigi_setup.py의 게이트로 판정
   │ 허용                   거부 → 툴은 실행되지 않음 (모델에게 "Permission denied")
   ▼
delete_file()    ←── 툴은 tooljigi를 모른다
```

건물 입구의 출입 게이트와 같다. 방마다 자물쇠를 다는 대신 입구 하나에서 출입증을 확인하면 모든 방이 보호된다. 그래서:

- 툴을 새로 추가해도 **자동으로 보호**된다(규칙에 없는 툴은 기본 거부). 툴마다 무언가를 붙이다 하나를 빠뜨려 무방비가 되는 일이 없다.
- 기존 툴 코드를 고치지 않고 tooljigi를 도입·제거할 수 있다.

### 프레임워크 없이 툴을 직접 부르는 앱이라면: `@jigi.protect`

LangChain·LangGraph·FastMCP처럼 "툴로 가는 길목"이 없는 앱(내 코드가 함수를 직접 호출)에서는 툴 함수에 데코레이터를 붙인다. 이 경우엔 툴 파일에 한 줄씩 들어간다.

```python
from myapp.jigi_setup import jigi

@jigi.protect
def delete_file(path: str) -> None: ...
```

| 방식 | 어디에 붙이나 | 장점 | 주의 |
| --- | --- | --- | --- |
| 길목 연결 (`JigiMiddleware`, `tool_node_kwargs`) | 프레임워크 설정 1곳 | 한 줄로 모든 툴, 새 툴도 자동, 툴 코드 그대로 | 프레임워크를 거친 호출만 검사. 내 코드가 툴 함수를 직접 부르면 그 호출은 통제 밖 |
| 데코레이터 (`@jigi.protect`) | 툴 함수마다 | 프레임워크 없이도, 직접 호출까지 검사 | 붙이지 않은 툴은 통제 밖(하나라도 빠뜨리면 그 툴은 무방비) |

이 표는 tooljigi README의 "Where tooljigi goes: three places" / "어디에 붙이나: 세 곳" 절에 실려 있다(2026-12-16 추가).

Playground는 LangChain을 쓰므로 길목 연결을 기본으로 하고, "내 프로젝트에 적용하기" 패널에서 두 방식을 모두 보여 준다.

```
tooljigi.toml                          ← ① 규칙 (누가, 어떤 툴, 어떤 인자, 예산, 승인)
playground_core/integration/
├─ jigi_setup.py                       ← ② Jigi 만들기 (게이트·sink·호출자 변환·사용자 정의 게이트)
└─ connect.py                          ← ③ 에이전트에 붙이기 1줄 + 호출자 지정
```

```python
# ② jigi_setup.py
from tooljigi import FunctionGate, Jigi
from tool_approve import ApprovalGate
from tool_args import ArgsGuard
from tool_budget import BudgetGate
from tool_locker import ToolLocker
from tool_logger import LoggerSink
from tool_rbac import RBACGate

def build_jigi(policy_file, *, to_principal, extra_sinks=(), approval_channel=None):
    return Jigi.from_file(
        policy_file,
        gates=[RBACGate, ToolLocker, ArgsGuard, BudgetGate, ApprovalGate(approval_channel),
               FunctionGate("money", money_rule), FunctionGate("ai_mark", ai_mark)],
        sinks=[LoggerSink, *extra_sinks],
        principal=to_principal,
    )

def money_rule(ctx): ...   # 03 문서
def ai_mark(ctx): ...      # 03 문서
```

```python
# ③ connect.py
def guard(middleware, jigi):
    from tooljigi.adapters.langchain import JigiMiddleware  # 함수 안 import: core가 LangChain 없이도 import되게(웹판)
    return [*middleware, JigiMiddleware(jigi)]       # 항상 마지막

async def run_as(jigi, person, session, agent, message):
    with jigi.context(person, session=session):      # 호출자는 서버가 정한다
        return await agent.ainvoke({"messages": [("user", message)]})
```

```python
# 툴 — tooljigi를 모른다
@tool
def read_file(path: str) -> dict:
    """Read a text file in the demo workspace."""
    return {"content": workspace.read(path)}
```

관찰·시연 영역은 `build_jigi`에 `extra_sinks=[console_sink]`, `approval_channel=ui_channel`을 넘기는 식으로 **도입 영역을 바꾸지 않고 바깥에서 끼운다.**

## 3. README에 넣을 "3단계" (초안, 5절과 같음)

1. **규칙을 적는다** — `tooljigi.toml`
2. **`Jigi`를 만든다** — 한 파일
3. **붙인다** — LangChain `middleware=[JigiMiddleware(jigi)]` / LangGraph `ToolNode(tools, **tool_node_kwargs(jigi))` / FastMCP `mcp.add_middleware(JigiMiddleware(jigi))` / 직접 `@jigi.protect`

툴 코드는 그대로 둔다. 권한을 바꿀 때는 `tooljigi.toml`만 고친다.

## 4. 앱 안에서 보여 주기: "내 프로젝트에 적용하기" 패널

권한관리 화면의 패널. 지금 Playground 정책을 그대로 가져갈 수 있게:

1. `pip install "tooljigi[all,langchain]"` (프레임워크 탭에 따라 바뀜)
2. 지금 정책의 `tooljigi.toml` (복사)
3. 프레임워크별 연결 코드 (탭: LangChain / LangGraph / FastMCP / `@jigi.protect`)

관찰·시연 영역 코드는 여기에 나오지 않는다.

## 5. README 문구 초안

> ### Using tooljigi in three places
>
> tooljigi stays out of your tool code. You touch three places, once:
>
> 1. **Rules** in `tooljigi.toml` — who may call which tool, argument rules, budgets, approvals.
> 2. **One setup file** that builds the `Jigi` (gates, audit log, how to read the caller).
> 3. **One line** where your framework runs tools: `JigiMiddleware(jigi)`, `tool_node_kwargs(jigi)`, or `@jigi.protect`.
>
> Your tools stay plain functions. To change who may do what, edit `tooljigi.toml`.

한국어판:

> ### tooljigi는 세 곳만 건드립니다
>
> 1. **규칙**: `tooljigi.toml` — 누가 어떤 툴을, 어떤 인자로, 얼마나, 누구 승인으로.
> 2. **세팅 파일 하나**: `Jigi`를 만드는 곳(게이트, 감사 로그, 호출자 읽는 법).
> 3. **한 줄 연결**: 프레임워크가 툴을 실행하는 곳에 `JigiMiddleware(jigi)` / `tool_node_kwargs(jigi)` / `@jigi.protect`.
>
> 툴 코드는 그대로입니다. 권한을 바꿀 때는 `tooljigi.toml`만 고칩니다.

## 6. tooljigi 쪽 개선 후보 (Playground를 만들며 발견하면 여기에 기록)

Playground는 라이브러리의 첫 실사용자다. "흩어지지 않게"를 해치는 불편은 우회하지 말고 여기에 적고, tooljigi 1.1에서 고친다.

| # | 불편 | 개선안 | 상태 |
| --- | --- | --- | --- |
| I1 | 설정에 `[rbac]`, `[args]`를 쓰고, 코드에서도 `gates=[RBACGate, ArgsGuard, ...]`를 또 적어야 한다(같은 정보가 두 곳에) | `Jigi.from_file("tooljigi.toml", gates="auto")`: 설정에 있는 섹션의 패밀리 게이트를 자동 등록(설치 안 됐으면 안내와 함께 오류). 기존 방식 유지 | 후보 (1.1) |
| I2 | tool-logger가 `fcntl`/`msvcrt`가 없는 환경(Pyodide)에서 기록 실패 | 잠금을 쓸 수 없으면 단일 프로세스 모드로 기록 | 1.0.1 (웹판 전 필수) |
| I3 | tool-budget이 SQLite를 안 써도 `sqlite3`를 import(Pyodide에서 실패) | `SQLiteStore`를 쓸 때만 import | 1.0.1 (웹판 전 필수) |
| I4 | 게이트별 소요시간을 알 수 없음(trail에 판정만) | trail 항목에 `duration_ms` 추가 검토 | 후보 |
| I5 | tool-locker가 LangChain 툴 객체를 읽지 못함: `args_schema`(pydantic 모델 **클래스**)를 인스턴스로 보고 `model_dump`를 불러 오류 → LangChain·LangGraph 어댑터와 함께 쓰면 모든 호출이 거부됨 | 모델 클래스는 `model_json_schema()`로 읽기. 테스트 추가 | **1.0.1 (수정 완료, 배포 필요)** |
| I6 | 감사 로그에 남기지 않는 "미리보기 판정"을 하려면 `[logger]` 섹션을 뺀 설정으로 `Jigi`를 하나 더 만들어야 함 | `jigi.check(..., record=False)` 같은 미리보기 옵션 검토 | 후보 |
| I7 | `jigi.filter(["read_file", ...])`처럼 **이름 문자열**을 넘기면, filter가 그 문자열을 툴 정의(`meta["tool"]`)로 넘김 → tool-locker가 정의를 못 읽음 | 항목이 `str`이면 정의를 넘기지 않기(`meta["tool"]` 생략) | **1.0.x 수정 후보** |
| I8 | tool-locker가 정의를 **못 읽은** 툴도 "바뀐 툴"로 기억(latch)해, 이후 그 툴의 모든 호출이 `tool_definition_changed`로 거부됨. 원인(읽기 실패)과 사유가 달라 찾기 어렵고, 잘못된 입력 한 번으로 모두가 막힘 | 읽기 실패는 그 호출만 `tool_definition_unreadable`로 거부하고 기억하지 않기(또는 사유를 그대로 유지) | **1.0.x 수정 후보** |
