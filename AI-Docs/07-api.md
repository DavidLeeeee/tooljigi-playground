# 07. 서버 API

- 주소: `http://127.0.0.1:<포트>/api/...` (포트는 시작 시 `READY port=…`로 전달)
- 인증: 모든 요청에 `Authorization: Bearer <시작 토큰>`. 없거나 다르면 401.
- 형식: JSON. 오류는 `{"error": {"code": "…", "message": "…"}}` (메시지에 민감값 없음).
- 시간: UTC ISO 8601.

## 1. 상태

| 메서드 | 경로 | 설명 |
| --- | --- | --- |
| GET | `/api/health` | `{"ok": true, "versions": {...}, "policy_version": 13, "kill_switch": false}` |
| GET | `/api/events?after=<seq>` | 이벤트 스트림(`text/event-stream`). `after`로 재연결 시 이어 받기. 15초마다 heartbeat |
| GET | `/api/events/recent?limit=500&request_id=` | 최근 이벤트 조회(콘솔 처음 열 때) |

## 2. 테스트

| 메서드 | 경로 | 본문 / 응답 |
| --- | --- | --- |
| POST | `/api/chat` | `{"person_id": "lead", "message": "...", "no_caller": false}` → `{"request_id": "r12"}`. 진행은 이벤트로, 최종 답은 `request.end` 이벤트와 아래 조회로 |
| GET | `/api/chat/{request_id}` | 상태(`running`/`waiting_approval`/`done`/`error`), 답변, 툴 호출 요약 |
| POST | `/api/chat/{request_id}/cancel` | 진행 중 요청 취소(대기 중 승인도 거부 처리) |
| POST | `/api/manual-run` | `{"person_id", "tool", "args"}` → 판정 + 결과 (`jigi.execute` 경유) |
| POST | `/api/check` | `{"person_id", "tool", "args"}` → 판정만 (`jigi.check`) |
| POST | `/api/session/reset` | `{"person_id"}` → 새 세션 ID |

## 3. 승인

| 메서드 | 경로 | 설명 |
| --- | --- | --- |
| GET | `/api/approvals?state=pending` | 대기 중 승인 목록 |
| POST | `/api/approvals/{id}` | `{"approved": true, "approver_id": "security"}` |

## 4. 툴

| 메서드 | 경로 | 설명 |
| --- | --- | --- |
| GET | `/api/tools` | 툴 목록(이름, 한국어 이름, 영역, 등급, 켜짐, 비용, 승인, 스키마) |
| PATCH | `/api/tools/{name}` | `{"enabled", "cost", "approval"}` → 정책 다시 생성 |
| POST | `/api/tools/{name}/tamper` | 정의 변조(시연) |
| POST | `/api/tools/{name}/restore` | 원래 정의로 |
| POST | `/api/locker/relock` | lock 갱신(검토 완료) + `reload()` |
| POST | `/api/workspace/reset` | 작업 폴더 초기화 |
| POST | `/api/workspace/open` | 탐색기로 열기 |

## 5. 정책·사람

| 메서드 | 경로 | 설명 |
| --- | --- | --- |
| GET | `/api/policy` | 구조화된 정책 + 현재 `tooljigi.toml` 텍스트 + 버전 |
| PUT | `/api/policy` | 구조화된 정책 저장 → toml 생성 → `Jigi` 재생성 |
| GET | `/api/policy/versions` | 버전 목록 / `GET /api/policy/versions/{v}` 내용 / `POST /api/policy/versions/{v}/restore` |
| GET | `/api/policy/matrix` | 사람 × 툴 판정표(`check()`로 계산) |
| GET | `/api/people` | 목록 / `POST` 추가 / `PUT /api/people/{id}` 수정 / `DELETE /api/people/{id}` |
| GET | `/api/people/{id}/overview` | 볼 수 있는 툴, 최근 판정, 예산 사용량 |

## 6. 비상정지

| 메서드 | 경로 | 설명 |
| --- | --- | --- |
| GET | `/api/kill-switch` | 상태 |
| PUT | `/api/kill-switch` | `{"on": true}` |

서버가 응답하지 않을 때를 대비해 Tauri는 STOP 파일 경로를 알고 있고, 단축키를 누르면 API 호출과 함께 파일도 직접 만든다.

## 7. 로그

| 메서드 | 경로 | 설명 |
| --- | --- | --- |
| GET | `/api/audit?date=&person=&tool=&verdict=&limit=` | 감사 로그 조회 |
| POST | `/api/audit/verify` | 전체 검증 결과 |
| POST | `/api/audit/tamper-demo` | 복사본 변조 후 검증 결과 |
| GET | `/api/diagnostics/log?tail=500&level=` | 진단 로그 |
| POST | `/api/diagnostics/bundle` | `{"include_audit": false}` → zip 파일 경로 |

## 8. 설정

| 메서드 | 경로 | 설명 |
| --- | --- | --- |
| GET | `/api/settings` | 제공사, 모델, 최대 툴 호출, 승인 시간, 인젝션 방어 문장, 키 등록 여부(앞 4자리) |
| PUT | `/api/settings` | 저장 |
| PUT | `/api/settings/api-key` | `{"provider": "anthropic", "key": "..."}` → keyring 저장. 응답에 키 없음 |
| DELETE | `/api/settings/api-key/{provider}` | 삭제 |
| POST | `/api/settings/api-key/{provider}/test` | 유효성 확인 |

## 9. 이벤트 스트림 형식

```
id: 1042
event: console
data: {"seq":1042,"layer":"JIGI","kind":"gate",...}

event: approval
data: {"id":"ap_7","request_id":"r12","call_id":"r12.3","person":{...},"tool":"send_email","args":{...},"reason":"approval_required","eligible_approvers":["lead","security"],"expires_at":"..."}

event: state
data: {"kill_switch":true,"policy_version":14}
```
