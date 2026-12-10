#!/usr/bin/env python3
"""등록된 프로젝트 전체 상황판 — 내 손이 필요한 프로젝트가 위로 온다. 표준 라이브러리만, 읽기 전용(fetch 만 함).

    python3 setup/overview.py              전체 (git fetch + 내게 온 이슈 조회, 프로젝트마다 병렬)
    python3 setup/overview.py --fast       fetch·이슈 조회 생략 (오프라인·빠르게)
    python3 setup/overview.py --json       기계가 읽을 JSON
    python3 setup/overview.py --all        손댈 것 없는 프로젝트도 자세히

프로젝트 목록은 sync.py 와 같은 등록 파일(~/.claude/harness-projects.txt)에 하네스 저장소 자신을 더한 것.
보는 것: 열린 세션(이름 #id) · 커밋 안 된 변경 · 푸시 안 한 커밋 · 원격보다 뒤 · 템플릿보다 뒤 · STATE 의 결정 대기 · 내게 온 이슈 · 마지막 커밋.
이 파일은 하네스 저장소 전용이다(프로젝트로 전파하지 않는다).
"""
import argparse
import datetime
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import modules as M  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def run(cmd, cwd, timeout=10):
    try:
        r = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout)
        return r.returncode, r.stdout.strip()
    except Exception:
        return 1, ""


def harness_behind(root):
    """템플릿의 공용 파일이 이 프로젝트가 받은 시점 뒤로 몇 커밋 바뀌었나 (sync.py check 와 같은 셈)."""
    m = M.read_manifest(root)
    if not m or not m.get("commit"):
        return None
    paths = [src for src, _ in M.all_files(m["modules"], m["profile"])] + M.snippets_of(m["modules"])
    rc, out = run(["git", "rev-list", "--count", f"{m['commit']}..HEAD", "--", *paths], M.HARNESS)
    return int(out or 0) if rc == 0 else None


def waiting(root):
    """STATE.md 의 '⏸ …' 절에서 항목 줄만 → (절 이름, 항목들). 빈 틀의 안내 문구((없음)·{{…}})와 취소선으로 끝낸 줄은 뺀다."""
    f = root / ".claude" / "STATE.md"
    if not f.exists():
        return "", []
    text = f.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"^## ⏸(.*?)$(.*?)(?=^## |\Z)", text, re.M | re.S)
    if not m:
        return "", []
    label = "결정 대기" if "결정" in m.group(1) else "대기"
    items = []
    for line in m.group(2).splitlines():
        s = line.strip()
        if s.startswith(("- ", "* ")) and "{{" not in s and not re.match(r"^[-*]\s*\(?없음\)?\.?$", s) \
                and not s.startswith(("- [x]", "- [X]", "- ~~", "* ~~")):
            items.append(re.sub(r"^[-*]\s*(\[ \]\s*)?", "", s))
    return label, items


def open_sessions():
    """지금 열려 있는 Claude 세션 — {폴더 경로: ["이름 #id앞4자", …]}. ~/.claude/sessions/<pid>.json 의 이름·폴더·id 만 읽는다.
    상태줄(setup/common/statusline.py)이 같은 #id 를 보여 주므로 창과 맞춰 볼 수 있다."""
    out = {}
    for f in (Path.home() / ".claude" / "sessions").glob("*.json"):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            key = str(Path(d["cwd"]).resolve())
            sid = d.get("sessionId", "")
            label = f"{d.get('name') or '(이름 없음)'} #{sid[:4]}"
            try:
                words = (Path.home() / ".claude" / "harness-roles" / sid).read_text(encoding="utf-8").split()
                role = {"coding": "코딩", "review": "검수", "normal": "일반"}.get(words[0] if words else "", "")
                if role:
                    label = f"[{role}] {words[1] if len(words) > 1 else '#' + sid[:4]}"
            except Exception:
                pass
            out.setdefault(key, []).append(label)
        except Exception:
            continue
    return out


def look(root, fast):
    root = Path(root)
    d = {"path": str(root), "name": root.name, "todo": [], "info": []}
    if run(["git", "rev-parse", "--git-dir"], root)[0] != 0:
        d["info"].append("git 저장소 아님")
        return d
    rc, branch = run(["git", "rev-parse", "--abbrev-ref", "HEAD"], root)
    has_remote = bool(run(["git", "remote"], root)[1])
    if has_remote and not fast:
        if run(["git", "fetch", "-q", "--no-tags"], root, timeout=15)[0] != 0:
            d["info"].append("fetch 실패(마지막 fetch 기준)")
    dirty = [l for l in run(["git", "status", "--porcelain"], root)[1].splitlines() if l.strip()]
    d["dirty"] = len(dirty)
    if dirty:
        d["todo"].append(f"커밋 안 된 변경 {len(dirty)}건")
    d["ahead"] = d["behind"] = 0
    if has_remote:
        rc, counts = run(["git", "rev-list", "--left-right", "--count", f"HEAD...origin/{branch}"], root)
        if rc == 0 and counts:
            d["ahead"], d["behind"] = (int(x) for x in counts.split())
            if d["ahead"]:
                d["todo"].append(f"푸시 안 한 커밋 {d['ahead']}개")
            if d["behind"]:
                d["todo"].append(f"원격보다 {d['behind']}커밋 뒤")
    else:
        d["info"].append("원격 없음")
    if root.resolve() != M.HARNESS.resolve():
        n = harness_behind(root)
        d["harness_behind"] = n
        if n:
            d["todo"].append(f"템플릿보다 {n}커밋 뒤")
    label, d["waiting"] = waiting(root)
    if d["waiting"]:
        d["todo"].append(f"{label} {len(d['waiting'])}건")
    d["issues"] = []
    if has_remote and not fast:
        rc, out = run(["gh", "issue", "list", "--assignee", "@me", "--state", "open", "--limit", "10",
                       "--json", "number,title"], root, timeout=12)
        if rc == 0:
            try:
                d["issues"] = json.loads(out or "[]")
            except ValueError:
                pass
            if d["issues"]:
                d["todo"].append(f"내게 온 이슈 {len(d['issues'])}건")
    rc, last = run(["git", "log", "-1", "--date=format:%Y-%m-%d",
                    "--format=%ad\t%s\t%(trailers:key=Worked-by,valueonly,separator=%x2C)"], root)
    if rc == 0 and last:
        parts = (last.split("\t") + ["", ""])[:3]
        d["last_date"], d["last_subject"], d["last_by"] = parts
    return d


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fast", action="store_true", help="fetch·이슈 조회 생략")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--all", action="store_true", help="손댈 것 없는 프로젝트도 자세히")
    a = ap.parse_args()

    roots = [str(M.HARNESS)] + [p for p in M.registered() if Path(p).resolve() != M.HARNESS.resolve()]
    with ThreadPoolExecutor(max_workers=8) as ex:
        rows = list(ex.map(lambda p: look(p, a.fast), roots))
    sess = open_sessions()
    for d in rows:
        d["sessions"] = sess.get(str(Path(d["path"]).resolve()), [])
    rows.sort(key=lambda d: (not d["todo"], d.get("last_date", "") and -int(d["last_date"].replace("-", ""))))

    if a.json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
        return 0

    today = datetime.date.today()
    need = [d for d in rows if d["todo"]]
    print(f"[전체 상황판] {today}  프로젝트 {len(rows)}곳 · 손댈 곳 {len(need)}곳" + ("  (--fast: fetch·이슈 생략)" if a.fast else ""))
    for d in rows:
        if not d["todo"] and not a.all:
            continue
        last = f"{d.get('last_date', '?')} {d.get('last_by') or ''}".strip()
        print(f"\n■ {d['name']}  — " + (" · ".join(d["todo"]) or "손댈 것 없음"))
        print(f"    마지막 {last}: {d.get('last_subject', '')[:70]}")
        if d.get("sessions"):
            print("    열린 세션: " + " · ".join(d["sessions"]))
        for w in d.get("waiting", [])[:4]:
            print(f"    ⏸ {w[:100]}")
        if len(d.get("waiting", [])) > 4:
            print(f"    ⏸ … 외 {len(d['waiting']) - 4}건")
        for it in d.get("issues", [])[:4]:
            print(f"    📨 #{it['number']} {it['title'][:90]}")
        if d["info"]:
            print("    (" + ", ".join(d["info"]) + ")")
    quiet = [d for d in rows if not d["todo"]]
    if quiet and not a.all:
        print("\n손댈 것 없음: " + ", ".join(f"{d['name']}({d.get('last_date', '?')[5:]})" for d in quiet))
    return 0


if __name__ == "__main__":
    sys.exit(main() or 0)
