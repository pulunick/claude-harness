---
description: 세션 마무리 — 체크포인트(BRAIN/STATE) → 공유 메모리 → 커밋(작업자 트레일러) → 푸시. 항상 이 순서로 끝낸다
---

세션을 정해진 순서로 닫는다. 인자(있으면 커밋 요약 힌트): $ARGUMENTS

## 1. 체크포인트
`/checkpoint`의 절차대로 `.claude/BRAIN.md`(이번 세션에 **사용자가 확정한 것만**)와 `.claude/STATE.md`를 갱신한다. STATE "다음 작업" 맨 위는 **상대가 다음 세션에 바로 시작할 수 있게** 파일 경로까지 구체적으로. 끝난 항목은 어느 절에 있든 `/checkpoint` 3번대로 빼고, 내가 잡았던 항목의 담당 표시를 정리한다. 고친 파일의 "마지막 갱신" 줄은 오늘 날짜와 이름만.

**이 세션이 `/role coding`이면 이 단계를 건너뛴다** — 두 세션 체제에서 체크포인트는 검수 세션 전담이다(`role.md` 공통). 대신 미완 항목·실기기 상태·이어 할 점을 검수 세션에 SendMessage로 보내고 2단계부터 진행한다. 6번 보고의 BRAIN·STATE 줄에는 "검수 세션에 넘김"이라고 적는다. `ListAgents`에 검수 세션이 없으면(먼저 닫힘 등) 건너뛰지 않고 직접 체크포인트한다. `normal`·`review` 세션은 그대로 이 단계를 한다.

## 2. 공유 메모리
이번 세션에서 **두 사람 모두의 Claude가 알아야 할 새 사실**(작업 규칙·선호·도구 함정·외부 링크)이 생겼으면 `.claude/memory/`에 적는다 — 규약은 `.claude/memory/README.md`.
- 파일 하나에 사실 하나, 접두 `feedback_` / `project_` / `reference_`. 같은 주제가 이미 있으면 그 파일을 고친다(새로 만들지 않는다).
- `MEMORY.md` 색인에 한 줄 추가(색인에 없으면 죽은 메모리다).
- 개인 사정(내 PC 경로, 내 취향)은 `local_` 접두 → 커밋되지 않는다.
- 저장소가 이미 기록하는 것(코드 구조·git 이력·CLAUDE.md 규칙)은 넣지 않는다.
- `feedback_`·`project_`에는 **Evidence**(이번 세션에서 관찰한 사실·날짜)를 반드시 쓴다. 관찰이 없으면 메모리가 아니라 추측이다 — 넣지 않는다.
- **이미 메모·규칙이 있는데 같은 실수가 또 나왔으면** 메모를 더 쓰거나 고치지 말고, 도구 호출 전 검사 훅(PreToolUse, 위반이면 exit 2)으로 막자고 사용자에게 제안한다 — 예외는 사용자가 허락한 요청에 표시를 달아서만 통과. 견본·붙이는 법은 템플릿 `optional/tool_gate/`(2026-12-09 pb-ai-video `gen_gate.py`).
- 새 메모리·규칙 수정 중 **이 프로젝트와 무관한 것**(도구 함정, 윈도우/맥 차이, 작업 방식)은 **하네스 템플릿 되가져갈 후보**다. 보고에 "템플릿 후보"로 적어 사용자가 정하게 한다(템플릿 저장소: 메모리 `reference_claude_harness_template` 또는 README).

## 3. 커밋 전 점검
```bash
git pull --rebase --autostash      # 충돌 시 멈추고 보고. 강제 금지. 아직 push 안 한 새 브랜치(upstream 없음)면 건너뛴다
python tools/harness/pending.py    # 맥은 python3. [PENDING] 목록 확인
python tools/harness/doctor.py     # 메모리 색인 1:1·STATE 담당 표기·날짜 등. FAIL 은 고치고 진행
git status --porcelain
```
`[UNKNOWN]`이면 "변경 없음"으로 취급하지 말고 사유를 보고한다. 하네스 자산(`.claude/**`·`tools/harness/**`·`.githooks/**`)을 고쳤으면 doctor 가 FAIL 0 인지 변경 전후로 대조한다 — 안전망을 고치는 작업일수록.

## 4. 스테이징 — 자동 스테이징 금지
`git add -A` / `git add .` 를 쓰지 않는다. **파일을 명시 나열**한다. 다음은 사용자가 명시 요청하지 않는 한 절대 올리지 않는다: `.mcp.json` · `.claude/settings.local.json` · `.claude/memory/local_*` · `local.properties` · `.env*` · `*.keystore` · `*.jks` · `img/candidates/` · 빌드 산출물. 스테이징 후 `git diff --cached --stat`을 보고하고, 파일명이 무해해 보여도 비밀값이 섞였는지 `git diff --cached`로 본다.

## 5. 커밋 메시지
```
<type>: <한 줄 요약>

<why 중심 1~2줄. what 은 diff 가 보여준다. STATE 항목을 가리킨다>

Worked-by: <who>@<machine>
```
- `type` ∈ `기능 | 수정 | 문서 | 하네스 | 에셋 | 설정 | 리팩터 | 체크포인트`
- `who`·`machine`은 `git config harness.who` / `git config harness.machine`에서 읽는다. **비어 있으면 커밋하지 말고** `python setup/common/link_memory.py`를 안내한다 — 이 트레일러가 "누가 어디서"의 근거다.
- `.githooks/prepare-commit-msg`가 `Worked-by`를 **자동으로 붙여 주고**, `pre-commit`이 금지 파일·비밀값·개인 절대경로를 막는다(`core.hooksPath` 설정된 기기). 훅이 막으면 `--no-verify`로 뚫지 말고 원인을 고친다.
- **트레일러는 마지막 문단 한 덩어리**여야 git이 인식한다. `Co-Authored-By:` 같은 다른 트레일러를 붙일 땐 `Worked-by:` **바로 다음 줄**에(사이에 빈 줄 금지). 커밋 후 `git log -1 --format='%(trailers:key=Worked-by)'`가 비어 있으면 `git commit --amend`로 고친다(푸시 전에만).
- 한국어. 개인 절대경로(`/Users/…`, `C:\…`)를 메시지·문서에 남기지 않는다 — 상대 기기에는 없는 경로다.
- 여러 성격이 섞였으면 커밋을 나눈다(예: 코드 1건 + `체크포인트:` 1건).

```bash
git commit -F - <<'MSG'
...
MSG
```
커밋이 됐는지 `git log -1 --stat`으로 본 뒤, push는 **따로 단독 Bash로** 실행한다(커밋과 한 호출에 묶거나 `&&`로 잇지 않는다 — 앞이 실패하면 push가 조용히 빠지거나, 커밋이 안 됐는데 push만 돈다).
```bash
git push origin HEAD        # 지금 있는 브랜치를 같은 이름으로 올린다 (새 브랜치면 -u 를 붙인다)
```
푸시 대상은 `main` 고정이 아니라 **현재 브랜치**다 — PR용 `이름/슬러그` 브랜치에서 `git push origin main`을 하면 성공으로 끝나지만 방금 커밋은 올라가지 않는다. 푸시 뒤 `git status -sb`로 원격과 같아졌는지 보고, 확인된 것만 "푸시 ✅"로 보고한다. 푸시가 거부되면 `git pull --rebase` 후 다시 푸시. `--force` / `--no-verify` / `reset --hard` 금지. 그래도 안 되면 보고하고 멈춘다.

## 6. 보고
```
## /wrap 완료 — <who>@<machine>
- BRAIN: <추가된 결정 n건 | 변경 없음>
- STATE: 다음 작업 1순위 = <한 줄>
- 메모리: <새 n건 / 갱신 n건 | 없음>
- 템플릿 후보: <프로젝트 무관 교훈·훅 수정 n건: 한 줄씩 | 없음>
- 커밋: <sha> <type>: <요약>  (파일 n개)
- 푸시: origin/<브랜치> ✅ | 실패 사유
- 상대에게 한마디: <다음 사람이 알아야 할 것 한 줄>
```
