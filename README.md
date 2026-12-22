# claude-harness — Claude Code 프로젝트의 작업 체계 (정본)

모든 프로젝트가 같은 뼈대(BRAIN/STATE·`/checkpoint`·훅)로 시작하고, 뼈대가 바뀌면 전부에 전파되게 하는 템플릿. 프로필 두 가지:

- **team** — 두 사람 이상이 각자 기기(맥/윈도우)에서 **같은 저장소**를 번갈아 작업. 인원수 제한은 없다 — 담당 표시·`Worked-by`·이슈 assignee가 이름 단위로 돈다. 아래 항목 전부
- **solo** — 혼자 작업(git 선택). BRAIN/STATE·`/checkpoint`·`/role`·doc-keeper·하네스 점검 훅만. `profiles/solo/`

## 처음 쓰는 사람 — 5분 시작

필요한 것: [Claude Code](https://claude.com/claude-code) · Git · Python 3.8+ (스크립트는 표준 라이브러리만). team 프로필의 `/issue`는 GitHub CLI(`gh`) 로그인. 문서·응답은 한국어 기준.

```bash
# 1. 하네스를 아무 데나 받는다 (이 폴더가 "하네스 홈" — 이후 모든 프로젝트가 여기서 공용 파일을 받는다)
git clone https://github.com/pulunick/claude-harness.git ~/claude-harness

# 2a. 혼자 하는 프로젝트 — 새 폴더든 기존 폴더든
python3 ~/claude-harness/setup/sync.py init ~/work/my-app --profile solo --title "내 앱" --desc "한 줄 설명"
cd ~/work/my-app && claude        # 세션에서 BRAIN/STATE 를 채워 가며 작업, 마무리는 /checkpoint

# 2b. 여럿이 한 저장소 — 아래 "team 프로젝트 시작"
```

- 하네스를 고쳐 쓰고 싶으면 **포크**해서 받는다. 프로젝트의 `.claude/harness.json`에 내 클론의 origin이 적히고, 내 포크에서 고친 것만 `sync.py --all`로 내 프로젝트들에 퍼진다.
- 원본을 따라가려면 하네스 홈에서 `git pull` → `python3 setup/sync.py --all`. 프로젝트에서 직접 고친 공용 파일은 덮어쓰지 않고 충돌로 알려 준다.
- `--with craft|film|post`는 **작성자 환경용 선택 모듈**이다(ArtCraft 앱 6종, `film/` 상위 폴더 관례). 해당 도구가 없으면 켜지 않는다 — 기본 `solo`·`team`만으로 완결된다. `--with phone`은 Android 실기기 QA(phone-harness + adb) 헬퍼·규칙이다. `--with style`은 화면·문구 규칙 세 장(재료 먼저 → 렌더 → 기계 검사 → 사람 판정)을 `docs/style/`에 심는다. `--with supabase`는 운영 Supabase DB 규칙(읽기 전용 조회 `tools/ops/read.sh`, 변경은 ask 권한 + 승인 문구)이다.
- CLAUDE.md에 나오는 전역 스킬(`craft`·`codex-image`)은 작성자 기기의 `~/.claude/skills/`에 있는 것이라 이 저장소에 없다. 없으면 그 줄은 무시하거나 지운다.

## 두 층 — 공용 파일과 프로젝트 소유 파일

| | 무엇 | 누가 고치나 |
|---|---|---|
| **공용** | `.claude/commands/*.md`(checkpoint·role·start·wrap·issue·mockup), `tools/harness/*.py`, `.githooks/`, `setup/common/`, 모듈 스크립트(`tools/craft.sh` 등). 목록은 `setup/modules.py` | **여기서만.** 고쳐 커밋 → `python3 setup/sync.py --all` 로 전파 |
| **소유** | `CLAUDE.md`, `.claude/BRAIN.md`·`STATE.md`, `.claude/settings.json`, `.mcp.json`, `.claude/agents/doc-keeper.md`, 메모리 | 각 프로젝트. 켤 때 한 번 만들어 주고(`CLAUDE.snippet.md`·`settings.snippet.json`) 그 뒤 sync는 안 건드린다 — 조각이 바뀌면 "✎ 수동 확인"으로 알려만 준다 |

각 프로젝트의 `.claude/harness.json`이 프로필·모듈·기준 커밋을 담고, `~/.claude/harness-projects.txt`가 등록 목록, `~/.claude/harness-home`이 이 저장소 위치다(기기마다 `sync.py init`/`--register`가 쓴다). 세션 시작 훅이 뒤처짐을 한 줄로 알리고, `sync.py <프로젝트>`가 3-way(기준 커밋 버전 vs 프로젝트 파일 vs 최신)로 갱신한다 — 프로젝트에서 손댄 공용 파일은 덮어쓰지 않고 충돌로 보고한다(되가져가거나 `--force`).

```bash
python3 setup/sync.py --list                     # 등록된 프로젝트와 기준 커밋
python3 setup/sync.py --all [--dry-run]          # 전부 갱신
python3 setup/sync.py <프로젝트> [--force]        # 하나만
python3 setup/sync.py --check <프로젝트>          # 훅용 (뒤처졌거나, 기준 커밋을 모르거나, STATE.md 가 2만 자를 넘을 때만 한 줄씩)
```

## solo 프로젝트 시작 (한 줄)

```bash
python3 <하네스 홈>/setup/sync.py init <폴더> --profile solo --with craft[,film|post] --title "<제목>" --desc "<한 줄>"
# 이미 돌아가는 프로젝트에 입힐 때는 --bare (CLAUDE.md 절·폴더 생성 생략, manifest·점검 훅·공용 파일만)
```

- **세션 플로우 고정**: `/start`(pull → 상황판 → 문서 → 할 일) ~ `/wrap`(체크포인트 → 메모리 → 커밋 → 푸시)
- **문서 하네스**: `.claude/BRAIN.md`(확정된 결정만) / `.claude/STATE.md`(진행 상태, 담당 표시) — 인수인계는 이 두 파일로
- **누가 어디서 했는지**: 커밋마다 `Worked-by: 이름@기기` 트레일러 — git 훅이 자동으로 붙인다
- **공유 메모리**: Claude 메모리 폴더를 저장소 `.claude/memory/`에 링크 → 한 사람의 Claude가 배운 것이 커밋으로 상대에게 간다
- **규칙은 글보다 장치로**: 금지 파일·비밀값·개인 절대경로는 `pre-commit`이 막고, `git push --force`·`reset --hard`·`git add -A` 같은 명령은 Claude 훅(`pre_gate.py`, solo 포함 모든 프로필)이 막는다 — git 명령에만 돌고, 가드가 고장 나면 그 git 명령을 막는다(`if`·`onFailure`, Claude Code 2.1.295+). `doctor.py`가 설치·규약을 한 번에 점검. 프로젝트에서 메모가 있는데도 같은 실수가 반복되면 같은 방식으로 그 도구 호출을 막는 훅을 단다(`optional/tool_gate/` 견본)
- **서로 넘기기**: `/issue` — 막힌 것·결정·부탁을 GitHub 이슈로 상대 담당 지정. PR은 선택
- 윈도우 상대방용 **부트스트랩 프롬프트**: Git·Claude Code만 사람이 깔고 나머지는 Claude가 셋업

## 남의 하네스가 깔린 폴더에 개인 규칙만 얹기 (덧씌우기)

회사·팀이 관리하는 하네스 폴더(`.claude/`가 다른 저장소로 가는 심링크이거나 `CLAUDE.md`가 다른 곳으로 전파되는 폴더)에서는 **`init.py`·`sync.py init`(`--bare` 포함)·`link_memory.py`·`install-craft`를 돌리지 않는다** — 전부 `.claude/`·`CLAUDE.md`에 쓰거나 메모리 링크를 다시 걸어서 그쪽 하네스에 섞인다. `~/.claude/harness-projects.txt`에도 등록하지 않는다(`sync.py --all`이 쓰려 든다). 대신 폴더 밖이거나 그쪽이 집어 가지 않는 자리 셋만 쓴다(2026-12-14 실제 적용·확인).

| 얹을 것 | 자리 | 비고 |
|---|---|---|
| 개인 규칙(협업 스타일, 크래프트 절, 그 폴더의 금지 사항) | 폴더 루트의 `CLAUDE.local.md` 한 장 | 첫 줄에 "그쪽 규칙과 충돌하면 그쪽이 우선, 여기 내용을 `CLAUDE.md`·`.claude`로 옮기지 않는다". 그쪽 동기화 스크립트가 이 파일을 집지 않는지 먼저 확인 |
| MCP(크래프트 등) | `claude mcp add --scope local <이름> -- <cli> mcp --automation-read-root <작업 폴더> --automation-write-root <작업 폴더>` | `~/.claude.json`에만 저장된다. 폴더의 `.mcp.json`은 쓰지 않는다(승인 상태가 `.claude/settings.local.json`에 남을 수 있다). 루트는 개인 작업 폴더 하나만, 루트 제한이 없는 filmcraft는 빼고, 작업 폴더는 미리 만든다 |
| 스킬·도구 | 전역 `~/.claude/skills/`, 하네스 도구는 복사하지 않고 `python3 "$(cat ~/.claude/harness-home)/tools/harness/shot.py" …`처럼 경로로 호출 | `/start`·`/wrap`·훅·BRAIN/STATE는 얹지 않는다(그쪽 절차와 겹친다) |

확인: 그 폴더에서 **세션을 새로 열고** `/context all` → "Memory files"에 `CLAUDE.local.md`, MCP 도구 목록에 등록한 서버가 보이면 된다(`/memory`는 파일을 열 뿐이라 로드 여부를 알려 주지 않는다).

## team 프로젝트 시작 (3단계)

```bash
# 1. 이 템플릿으로 저장소 만들기 — GitHub "Use this template" 또는
gh repo create <owner>/<project> --private --template <owner>/claude-harness --clone
cd <project>

# 2. 자리표시자 채우기 (프로젝트명·GitHub 경로·멤버 이름:기기 목록, 첫 멤버 = 나). 인자 없이 실행하면 물어본다
python3 setup/init.py --project <project> --title "<한글 제목>" --owner <owner> \
    --members <나>:mac,<동료1>:win,<동료2>:mac

# 3. 내 기기 신원 + 메모리 링크 + git 훅 활성화, 그리고 첫 커밋
python3 setup/common/link_memory.py --who <나> --machine mac
claude      # → /start
```

`init.py`가 하는 일: `{{PROJECT}}` 같은 자리표시자를 전부 치환하고, 프로젝트용 README로 바꾸고, 오늘 날짜를 BRAIN/STATE에 찍고, `--with craft,…`로 모듈을 켜고, `.claude/harness.json`을 써서 이후 `sync.py`로 공용 파일을 받게 하고, `/issue`용 라벨 6종을 만드는 `gh` 명령을 알려 준다(`--labels`를 주면 직접 만든다). 다른 멤버에게는 `setup/windows/bootstrap-prompt.md`의 회색 박스를 메신저로 보내면 된다(이름 부분만 그 사람 것으로).

## 구성

| 경로 | 역할 |
|---|---|
| `CLAUDE.md` | 프로젝트 규칙 정본 (init 이 제목·이름을 채움). `AGENTS.md`는 다른 에이전트용 진입점 |
| `.claude/BRAIN.md` · `STATE.md` | 확정 / 진행. 뼈대만 있고 1~7장은 프로젝트가 채운다. 8장(작업 체계)은 이 하네스 설명 |
| `.claude/commands/` | `/start` `/wrap` `/checkpoint` `/role` `/issue` `/mockup` |
| `.claude/agents/doc-keeper.md` | BRAIN/STATE 갱신 전담 에이전트 (프로젝트 문서 목록을 품으므로 소유 파일) |
| `.claude/settings.json` | 훅(SessionStart·Stop·PreToolUse) + 읽기 전용 명령 허용 목록. 기기별 `settings.local.json`은 커밋 안 함 |
| `.claude/memory/` | 공유 메모리. 규약은 안의 README. `feedback_*` 3건은 협업 스타일 기본값 — 안 맞으면 지운다 |
| `.githooks/` | `prepare-commit-msg`(트레일러) · `pre-commit`(금지 파일·비밀값·절대경로) |
| `tools/harness/` | `session_start.py`(상황판) · `pending.py`(미커밋 알림) · `pre_gate.py`(파괴적 명령 차단) · `doctor.py`(점검) · `shot.py`(화면 캡처: 원하는 폭·라이트/다크·가로 넘침 확인) |
| `setup/` | `init.py`(team 초기화) · `sync.py`(solo 초기화·공용 파일 전파·뒤처짐 점검) · `modules.py`(공용/소유 표, 모듈 켜기) · `common/link_memory.py`(신원·메모리 링크·훅 경로) · `common/statusline.py` · `README.md`(기기별 설치) · `windows/bootstrap-prompt.md` |
| `profiles/solo/` | solo 프로필의 소유 파일 뼈대 (CLAUDE.md·BRAIN·STATE·settings·doc-keeper) |
| `.github/` | 이슈·PR 템플릿 (`/issue`와 같은 틀) |
| `optional/craft/` | **선택 모듈(작성자 환경)** — ArtCraft 디자인 앱 6종 MCP. team은 설치 스크립트 + 프로젝트 스킬 사본(윈도우 상대용, 전역 스킬 `craft`와 같은 내용의 사본 — 한쪽을 고치면 그대로 복사해 맞춘다, 2026-11-02 합침), solo는 `.mcp.json`·CLAUDE 절만(전역 스킬 사용) |
| `optional/film/` | **선택 모듈(작성자 환경)** — 영상 프로젝트 뼈대(`film/` 아래): `/update`·`tools/craft.sh`·폴더·영상용 BRAIN/STATE·`.mcp.json` 본. 옛 `film/_template` 흡수 |
| `optional/post/` | **선택 모듈(작성자 환경)** — SNS 게시물 채널 뼈대(글 + 15~30초 세로 영상, 어디에 두든 혼자 섬): `docs/01_게시물/<날짜_슬러그>/post.md` 틀·세로·자막 기본·`tools/craft.sh`. film과 택1 |
| `optional/phone/` | **선택 모듈** — Android 실기기 QA(phone-harness 0.3.3 + adb): `tools/phone/` 헬퍼(preflight·see·tap·shot·type_ko, 누르지 않는 목록 거부)·`docs/phone-qa.md`·CLAUDE '실기기 QA' 절. 기기·앱은 `phone.json`, 앱 고유 명령은 `app.py`(프로젝트 소유). usroom에서 옮김(2026-11-11) |
| `optional/style/` | **선택 모듈** — 화면과 글에서 AI 티를 줄이는 규칙 세 장(`docs/style/` 디자인 규칙·한국어 문구 규칙·검증 체크리스트, 프로젝트 소유 사본)과 CLAUDE '화면·문구 규칙' 절. 근거와 한계는 `optional/style/README.md` |
| `optional/tool_gate/` | **견본(모듈 아님, 전파 안 함)** — 도구 호출 입력을 검사하는 PreToolUse 훅 뼈대·settings 예시·붙이는 법. 메모가 있는데도 같은 실수가 다시 나올 때 프로젝트가 복사해 쓴다(pb-ai-video `gen_gate.py`, 2026-12-09) |
| `optional/supabase/` | **선택 모듈** — 운영 Supabase DB: `tools/ops/read.sh`(`set transaction read only` + 트랜잭션 제어·주석 거부, 이름 쿼리는 프로젝트 소유 `tools/ops/queries/`)·`docs/supabase-ops.md`(변경 절차·승인 문구 화이트리스트·마이그레이션·함정)·CLAUDE '운영 DB' 절·settings allow/ask. usroom 12-08 결정에서 옮김 |

## 전제

- 두 사람 모두 Claude Code + Git + Python 3.8+ (훅 스크립트가 표준 라이브러리만 쓴다). `/issue`를 쓰려면 GitHub CLI(`gh`) 로그인
- 기본 브랜치 `main`에 모두 직접 커밋(충돌 나면 `pull --rebase`). 남의 담당 영역·되돌리기 어려운 변경만 브랜치 + PR. 인원이 많아지면(4명 이상) PR 기본으로 바꾸는 쪽이 안전하다
- 응답·문서는 한국어 기준으로 쓰여 있다

## 이 템플릿 자체를 고칠 때

하네스를 쓰는 프로젝트에서 개선한 것(훅 수정, 커맨드 문구)은 여기로 되가져온다 — 공용 파일은 프로젝트에서 고치면 다음 sync 때 충돌로 잡히니, 처음부터 여기서 고쳐 커밋하고 `sync.py --all`. 프로젝트 고유값(이름·저장소 경로)은 넣지 않는다 — `grep -rn '{{' .`로 자리표시자가 남아 있는 게 정상인 저장소다. `sync.py`는 커밋 안 된 변경이 있으면 멈춘다(기준 커밋과 복사본이 어긋나지 않게). `sync.py`·`modules.py`를 고쳤으면 `python3 setup/test_sync.py`, `pre_gate.py`를 고쳤으면 `python3 tools/harness/test_pre_gate.py`로 확인한다(둘 다 실제 프로젝트를 건드리지 않는다).
