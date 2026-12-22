#!/usr/bin/env python3
"""하네스 공용 파일을 프로젝트에 입히고(init) 갱신하고(sync) 뒤처짐을 알린다(check). 표준 라이브러리만.

    python3 setup/sync.py init <프로젝트> --profile solo [--with craft,film|post] [--title "제목"] [--desc "한 줄"] [--bare]
        새 폴더든 기존 프로젝트든 하네스를 입힌다. 프로젝트 소유 파일(CLAUDE.md·BRAIN·STATE·settings)은 없을 때만 만들고,
        공용 파일은 복사하고, .claude/harness.json 을 쓰고, ~/.claude/harness-projects.txt 에 등록한다.
        --bare: 이미 돌아가는 프로젝트에 입힐 때 — CLAUDE.md 절 추가·폴더 생성 같은 enable 은 생략.
        team 프로필은 `gh repo create --template` + setup/init.py 경로를 쓴다(이 명령은 manifest 만 보강).
        기존 프로젝트에 모듈 더하기도 init 이다: `init <프로젝트> --with supabase` (--profile 생략 = manifest 그대로, 켠 모듈의 enable 만 돈다).
    python3 setup/sync.py <프로젝트> [--dry-run] [--force]       공용 파일 갱신 (3-way: 프로젝트가 손댄 파일은 충돌로 보고만)
    python3 setup/sync.py --all [--dry-run]                      등록된 프로젝트 전부
    python3 setup/sync.py --check <프로젝트>                      SessionStart 훅용 — 뒤처졌거나, 기준 커밋을 모르거나, STATE 가 너무 클 때만 한 줄씩
    python3 setup/sync.py --list                                 등록된 프로젝트와 상태

규칙: 하네스에 커밋 안 된 변경이 있으면 sync 는 멈춘다(manifest 의 commit 이 실제 복사본과 어긋나지 않게).
      manifest 의 commit 은 "그 프로젝트가 받는 경로가 마지막으로 바뀐 시점" 이다 — 하네스 HEAD 보다 뒤여도 받을 것이 없으면 정상.
고친 뒤에는 `python3 setup/test_sync.py`.
"""
import argparse
import json
import os
import select
import shlex
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import modules as M  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def git(*args, timeout=10):
    try:
        r = subprocess.run(["git", "-C", str(M.HARNESS), *args], capture_output=True, timeout=timeout)
        return r.returncode, r.stdout
    except Exception:
        return 1, b""


def head():
    rc, out = git("rev-parse", "HEAD")
    return out.decode().strip() if rc == 0 else ""


def show(commit, rel):
    rc, out = git("show", f"{commit}:{rel}")
    return out if rc == 0 else None


def dirty():
    rc, out = git("status", "--porcelain")
    return bool(out.strip())


def _lf(b):
    # .gitattributes 의 *.ps1 eol=crlf 처럼 작업 사본은 CRLF, git show 는 LF → 줄바꿈 차이는 같은 것으로
    return b.replace(b"\r\n", b"\n") if b is not None else None


def sync_project(root, dry=False, force=False, quiet=False, fresh=()):
    root = Path(root).resolve()
    m = M.read_manifest(root)
    if not m:
        print(f"{root}: .claude/harness.json 없음 → sync.py init 먼저")
        return 1
    profile, mods, base_commit = m["profile"], m["modules"], m.get("commit") or ""
    cur = head()
    cfg = root / ".claude" / "settings.json"
    if cfg.exists():
        json.loads(cfg.read_text(encoding="utf-8"))  # 깨졌으면 여기서 멈춘다 — 파일을 반쯤 바꾼 뒤에 실패하지 않게
    added, updated, conflicts, same = [], [], [], 0
    for src, dst in M.all_files(mods, profile):
        s_path = M.HARNESS / src
        if not s_path.exists():
            continue
        s = s_path.read_bytes()
        d = root / dst
        if d.exists() and _lf(d.read_bytes()) == _lf(s):
            same += 1
            continue
        base = show(base_commit, src) if base_commit else None
        if not d.exists():
            added.append(dst)
        elif force or (base is not None and _lf(d.read_bytes()) == _lf(base)):
            updated.append(dst)
        else:
            conflicts.append(dst)
            continue
        if not dry:
            d.parent.mkdir(parents=True, exist_ok=True)
            d.write_bytes(s)
            if s_path.stat().st_mode & 0o111:
                d.chmod(d.stat().st_mode | 0o111)
    # 커밋 가드 훅은 settings.json(소유) 안이지만 하네스가 맞춘다 — pre_gate.py 를 받는 프로젝트만
    gate = False
    if not dry and (root / "tools/harness/pre_gate.py").exists():
        gate = M.ensure_gate_hook(root)
    # 프로젝트 소유 파일에 합쳐진 조각이 바뀌었으면 손으로 볼 것
    changed_snips = []
    if base_commit and base_commit != cur:
        for sn in M.snippets_of([x for x in mods if x not in fresh]):  # 방금 켠 모듈의 조각은 막 붙인 판이라 제외
            rc, out = git("diff", "--quiet", base_commit, cur, "--", sn)
            if rc == 1:
                changed_snips.append(sn)
    # manifest 의 commit 은 이 프로젝트가 받는 경로(공용 파일·조각)가 하네스에서 바뀌었을 때만 옮긴다.
    # 무관한 하네스 커밋마다 옮기면 프로젝트마다 harness.json 한 줄짜리 커밋이 생긴다. 안 옮겨도 3-way 기준(base)의
    # 내용은 같고, --check 는 이 경로를 건드린 커밋만 세므로 조용하다. 판정 불가(기준 커밋이 사라짐 등)면 옮긴다.
    moved = True
    if base_commit and not (added or updated):
        paths = [src for src, _ in M.all_files(mods, profile)] + M.snippets_of(mods)
        rc, _ = git("diff", "--quiet", base_commit, cur, "--", *paths)
        moved = rc != 0
    if not dry and not conflicts and moved:
        M.write_manifest(root, profile, mods, cur)
    if quiet and not (added or updated or conflicts or changed_snips or gate):
        return 0
    tag = "(dry-run) " if dry else ""
    print(f"{tag}{root.name} [{profile}: {','.join(mods)}] 동일 {same}" +
          (f" · 추가 {len(added)}" if added else "") + (f" · 갱신 {len(updated)}" if updated else "") +
          (f" · ⚠ 충돌 {len(conflicts)}" if conflicts else ""))
    for f in added:
        print(f"  + {f}")
    for f in updated:
        print(f"  ↻ {f}")
    for f in conflicts:
        print(f"  ⚠ {f} — 프로젝트에서 손댄 공용 파일. 하네스로 되가져가거나 --force 로 덮어쓴다")
    if gate:
        print("  ↻ .claude/settings.json — 커밋 가드 훅(PreToolUse pre_gate) 맞춤")
    for sn in changed_snips:
        print(f"  ✎ {sn} 이 바뀜 — 프로젝트 소유 파일(CLAUDE.md/settings.json/.mcp.json)에 손으로 반영할지 확인")
    if conflicts and not dry:
        print("  충돌이 있어 manifest 의 commit 은 그대로 둔다")
    return 2 if conflicts else 0


# STATE 는 "지금"만 담는다 — 넘으면 알리기만 한다(막지 않음). 한 번에 다 읽히는 크기로 잡았다 (2026-12-22)
STATE_MAX, LINE_MAX = 20000, 1500


def check_base(root):
    """템플릿보다 뒤처졌거나, 뒤처졌는지 알 수 없으면 한 줄."""
    m = M.read_manifest(root)
    if not m:
        return None
    fix = f"python3 {shlex.quote(str(M.HARNESS / 'setup/sync.py'))} {shlex.quote(str(root))}"
    base, cur = m.get("commit") or "", head()
    if not cur:
        return f"[하네스] 템플릿의 git 기록을 못 읽어 뒤처졌는지 알 수 없음 ({M.HARNESS})"
    if cur == base:
        return None
    # 기준을 모르는 것은 "최신"이 아니다 — 침묵하면 갱신을 못 받는 채로 남는다
    if not base or git("cat-file", "-e", base + "^{commit}")[0] != 0:
        why = (f"템플릿에서 못 찾음({base[:7]}) — 템플릿이 옛것이면 거기서 git pull 먼저" if base
               else "모름(비어 있음) — 충돌이 나오면 정리해야 풀린다")
        return f"[하네스] 기준 커밋을 {why} → {fix}"
    paths = [src for src, _ in M.all_files(m["modules"], m["profile"])] + M.snippets_of(m["modules"])
    rc, out = git("rev-list", "--count", f"{base}..{cur}", "--", *paths)
    if rc != 0:
        return f"[하네스] 템플릿과 비교하지 못함(git rev-list 실패) → {fix}"
    n = int(out.decode().strip() or 0)
    if not n:
        return None
    rc, names = git("diff", "--name-only", base, cur, "--", *paths)
    files = [l for l in names.decode().splitlines() if l.strip()]
    if rc == 0 and not files:  # 고쳤다가 되돌린 커밋 — 받을 것이 없는데 알리면 sync 를 해도 안 꺼진다
        return None
    return (f"[하네스] 템플릿보다 {n}커밋 뒤 ({len(files)}파일: {', '.join(Path(f).name for f in files[:4])}"
            f"{' …' if len(files) > 4 else ''}) → {fix}")


def hook_source():
    """SessionStart 훅이 stdin 으로 주는 JSON 의 source(startup·resume·clear·compact). 손으로 돌리거나 못 읽으면 ""."""
    try:
        if sys.stdin.isatty() or not select.select([sys.stdin], [], [], 0.2)[0]:
            return ""
        return json.loads(os.read(sys.stdin.fileno(), 1 << 16).decode("utf-8", "replace")).get("source") or ""
    except Exception:  # 윈도우의 select 는 파이프를 못 본다 → 모름으로 두고 알린다
        return ""


def check_state(root):
    """STATE.md 가 너무 크거나 한 줄이 너무 길면 한 줄. 압축 뒤에 도는 훅에서는 되풀이하지 않는다."""
    p = root / ".claude" / "STATE.md"
    if not (root / M.MANIFEST).exists() or not p.exists():
        return None
    text = p.read_text(encoding="utf-8", errors="replace")
    long_lines = sum(len(l) > LINE_MAX for l in text.splitlines())
    what = ([f"{len(text):,}자(기준 {STATE_MAX:,}자)"] if len(text) > STATE_MAX else []) + \
           ([f"{LINE_MAX:,}자 넘는 줄 {long_lines}개"] if long_lines else [])
    if not what or hook_source() == "compact":
        return None
    return f"[하네스] STATE.md 가 큼: {' · '.join(what)} — 한 번에 다 안 읽힐 수 있다. 다음 /checkpoint 때 끝난 항목부터 docs/log/ 로 옮긴다(지금 따로 정리하지 않아도 됨)"


def check(root):
    """훅용: 알릴 것이 있을 때만 한 줄씩. 점검이 실패해도 세션은 막지 않되(종료코드 0) 실패했다고 적는다."""
    root = Path(root).resolve()
    for fn in (check_base, check_state):
        try:
            line = fn(root)
        except Exception as e:
            line = f"[하네스] 점검 실패({fn.__name__}) — {type(e).__name__}: {e}"
        if line:
            print(line)


def init(root, profile, with_mods, title, desc, bare=False):
    root = Path(root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    existing = M.read_manifest(root)
    # 기존 프로젝트에 모듈을 더할 때 --profile 을 빼면 manifest 의 프로필을 쓴다(기본 solo 로 team 을 덮지 않게)
    profile = profile or (existing or {}).get("profile") or "solo"
    if existing and existing.get("profile") and existing["profile"] != profile:
        sys.exit(f"이 프로젝트는 {existing['profile']} 프로필이다 — --profile {profile} 로 바꾸지 않는다(--profile 을 빼면 그대로)")
    mods = list(dict.fromkeys(M.PROFILE_DEFAULTS[profile] + with_mods))
    had = set(existing["modules"]) if existing else set()
    if existing:
        mods = list(dict.fromkeys(existing["modules"] + mods))
    notes = []
    if profile == "team" and not (root / ".claude" / "commands" / "start.md").exists():
        print(f"team 프로필의 새 프로젝트는 `gh repo create --template {M.harness_url().replace('https://github.com/', '')}` 후 `setup/init.py` 로 만든다. "
              "여기서는 기존 team 저장소에 manifest 만 입힌다.")
    # 프로필 뼈대가 모듈 enable 보다 먼저다 — enable 이 CLAUDE.md 에 절을 붙이며 파일을 만들면 뼈대가 '이미 있음'으로 건너뛴다(빈 새 폴더에서 프로필 본문이 빠짐, 2026-12-17 deckroom)
    if profile == "solo":
        import datetime
        made = M.install_profile(root, "solo", {"PROJECT_TITLE": title or root.name, "DESCRIPTION": desc or "",
                                                 "DATE": datetime.date.today().isoformat(),
                                                 # film/ 아래 채널만 브리지 포트를 배정표에 적는다 (밖이면 headless .mcp.json 이라 할 일 없음)
                                                 "FILM_PORT_TASK": "- [ ] `.mcp.json`의 `<film포트>`·`<effect포트>`를 `../README.md` 배정표에 적고 채우기\n"
                                                 if M.film_parent(root) else ""}, mods)
        notes += [f"만듦: {f}" for f in made]
    else:
        M.merge_settings(root, {"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": M.CHECK_HOOK}]}]}})
    for mod in mods:
        # 이미 켜 둔 모듈의 enable 은 다시 돌리지 않는다 — 기존 프로젝트에 모듈을 더할 때 settings·.gitignore 를 건드리지 않게
        if bare or mod in ("core", "team") or mod in had:
            continue
        notes += M.enable(mod, root, profile, mods)
    M.write_manifest(root, profile, mods, existing["commit"] if existing and existing.get("commit") else "")
    M.register(root)
    print(f"{root.name}: 프로필 {profile}, 모듈 {','.join(mods)} — 등록됨 ({M.REGISTRY})")
    for n in notes:
        print("  · " + n)
    # 공용 파일: 없는 건 추가, 이미 있는데 다르면 충돌로 보고 (기존 프로젝트를 입힐 때 고친 흔적을 지우지 않게) → 보고 --force
    return sync_project(root, fresh=set(mods) - had)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", nargs="*")
    ap.add_argument("--profile", choices=["solo", "team"], default=None, help="init: 새 프로젝트 기본 solo, 기존 프로젝트는 manifest 의 프로필")
    ap.add_argument("--with", dest="with_mods", default="", help="모듈 목록 쉼표 구분: craft,film,post,mockup,phone,style,supabase (film·post 는 택1)")
    ap.add_argument("--title"); ap.add_argument("--desc")
    ap.add_argument("--bare", action="store_true", help="init: 기존 프로젝트에 manifest·점검 훅·공용 파일만 (CLAUDE.md 절·폴더 등 enable 생략)")
    ap.add_argument("--all", action="store_true"); ap.add_argument("--list", action="store_true")
    ap.add_argument("--check", metavar="PROJECT")
    ap.add_argument("--dry-run", action="store_true"); ap.add_argument("--force", action="store_true")
    ap.add_argument("--allow-dirty", action="store_true", help="하네스에 커밋 안 된 변경이 있어도 진행(검증용)")
    a = ap.parse_args()

    if a.check:
        return check(a.check)
    if a.list:
        for p in M.registered():
            m = M.read_manifest(p) or {}
            print(f"{p}  [{m.get('profile','?')}: {','.join(m.get('modules', []))}]  {m.get('commit','')[:7]} {m.get('synced','')}")
        return 0
    if not a.allow_dirty and dirty():
        sys.exit("하네스에 커밋 안 된 변경이 있다 — 먼저 커밋하고 sync (manifest 의 commit 과 복사본이 어긋나지 않게). 검증만이면 --allow-dirty")
    if a.target and a.target[0] == "init":
        if len(a.target) < 2:
            sys.exit("init <프로젝트 경로>")
        mods = [x for x in a.with_mods.split(",") if x]
        bad = [x for x in mods if x not in M.MODULES]
        if bad:
            sys.exit(f"모르는 모듈: {bad} (가능: {list(M.MODULES)})")
        if "film" in mods and "post" in mods:
            sys.exit("film 과 post 는 같이 켜지 않는다 — 유튜브 회차형은 film, SNS 게시물형은 post")
        return init(a.target[1], a.profile, mods, a.title, a.desc, bare=a.bare)
    if a.with_mods or a.profile:
        sys.exit("--with·--profile 은 init 에서만 쓴다 — 기존 프로젝트에 모듈 추가는 "
                 f"`python3 setup/sync.py init <프로젝트> --with {a.with_mods or '<모듈>'}` (프로필은 manifest 그대로)")
    targets = M.registered() if a.all else a.target
    if not targets:
        ap.print_help()
        return 1
    rc, failed = 0, []
    for t in targets:
        try:
            rc = max(rc, sync_project(t, dry=a.dry_run, force=a.force, quiet=a.all))
        except Exception as e:
            if not a.all:
                raise
            # 한 곳이 깨져도 나머지는 받는다. 대신 끝에 이름을 모아 적고 실패로 끝낸다
            failed.append(Path(t).name)
            print(f"{t}: ✗ 실패, 건너뜀 — {type(e).__name__}: {e}" +
                  (" (.claude/harness.json 이나 settings.json 이 깨졌는지 볼 것)" if isinstance(e, json.JSONDecodeError) else ""))
    if failed:
        print(f"== 실패 {len(failed)}곳: {', '.join(failed)} ==")
        rc = max(rc, 3)
    return rc


if __name__ == "__main__":
    sys.exit(main() or 0)
