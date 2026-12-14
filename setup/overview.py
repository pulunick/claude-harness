#!/usr/bin/env python3
"""등록된 프로젝트 전체 상황판 — 내 손이 필요한 프로젝트가 위로 온다. 표준 라이브러리만, 읽기 전용(fetch 만 함).

    python3 setup/overview.py              전체 (git fetch + 내게 온 이슈 조회, 프로젝트마다 병렬)
    python3 setup/overview.py --fast       fetch·이슈 조회 생략 (오프라인·빠르게)
    python3 setup/overview.py --json       기계가 읽을 JSON ({projects, sessions})
    python3 setup/overview.py --sessions   열린 세션만 JSON (가볍다 — 상황판 앱이 몇 초마다 부른다)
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


ROLE = {"coding": "코딩", "review": "검수", "normal": "일반"}


def last_question(sid):
    """쉬는 세션이 질문으로 끝났는지 본다: 대화 기록(~/.claude/projects/*/<세션 id>.jsonl)의 끝 300KB 에서
    마지막 어시스턴트 글을 찾아, 끝 세 줄 가운데 물음표로 끝나는 줄을 돌려준다(없으면 빈 문자열)."""
    try:
        f = next((Path.home() / ".claude" / "projects").glob(f"*/{sid}.jsonl"))
        with open(f, "rb") as fh:
            fh.seek(0, 2)
            fh.seek(max(0, fh.tell() - 300_000))
            lines = fh.read().decode("utf-8", "ignore").split("\n")
        for line in reversed(lines):
            if '"assistant"' not in line:
                continue
            try:
                d = json.loads(line)
            except Exception:
                continue
            if d.get("type") != "assistant" or d.get("isSidechain"):
                continue
            c = (d.get("message") or {}).get("content")
            text = "\n".join(b.get("text", "") for b in c if isinstance(b, dict) and b.get("type") == "text") if isinstance(c, list) else str(c or "")
            if not text.strip():
                continue
            for ln in reversed([x.strip() for x in text.splitlines() if x.strip()][-3:]):
                if ln.rstrip("*_`) ").endswith(("?", "？")):
                    return ln.lstrip("#>-* ").replace("**", "")[:120]
            return ""
    except Exception:
        pass
    return ""


def open_sessions():
    """지금 열려 있는 Claude 세션 목록. ~/.claude/sessions/<pid>.json 의 이름·폴더·id·상태를 읽고,
    /role 이 적어 둔 ~/.claude/harness-roles/<세션 id> 의 역할·번호를 붙인다. 프로세스가 죽은 기록은 뺀다.
    status: busy(작업 중) · waiting(사용자 답·승인 대기, waiting_for 에 이유) · idle(쉬는 중).
    쉬는 세션이 질문으로 끝났으면 question 에 그 줄을 담는다(대화 기록은 마지막 답만 본다)."""
    import os
    recs = []
    for f in (Path.home() / ".claude" / "sessions").glob("*.json"):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            try:
                os.kill(int(d["pid"]), 0)
            except PermissionError:
                pass
            except Exception:
                continue
            recs.append(d)
        except Exception:
            continue
    # 터미널 세션이 대화를 백그라운드 작업으로 넘겨 두면(parkedJobId) 대화는 그 bg 작업에서 이어지고
    # 화면은 원래 터미널에 붙어 있다 → bg 작업을 그 터미널 것으로 보고, 멈춰 있는 터미널 쪽 기록은 뺀다
    jobs = {d.get("jobId") for d in recs if d.get("kind") == "bg" and d.get("jobId")}
    hosts = {d["parkedJobId"]: d for d in recs if d.get("parkedJobId") in jobs}
    out = []
    for d in recs:
        try:
            if d.get("parkedJobId") in jobs or d.get("spare"):  # spare: 미리 띄워 둔 예비 프로세스(대화 없음)
                continue
            host = hosts.get(d.get("jobId")) if d.get("kind") == "bg" else None
            if host:
                d = {**d, "cwd": host.get("cwd") or d["cwd"], "kind": host.get("kind") or "interactive"}
            sid = d.get("sessionId", "")
            role = ref = ""
            try:
                words = (Path.home() / ".claude" / "harness-roles" / sid).read_text(encoding="utf-8").split()
                role = ROLE.get(words[0] if words else "", "")
                ref = words[1] if role and len(words) > 1 else ""
            except Exception:
                pass
            out.append({"id": sid[:4], "ref": ref, "role": role, "title": d.get("name") or "",
                        "folder": Path(d["cwd"]).name, "path": str(Path(d["cwd"]).resolve()),
                        "status": d.get("status") or "", "waiting_for": d.get("waitingFor") or "",
                        "since": d.get("statusUpdatedAt") or 0, "kind": d.get("kind") or "",
                        "question": last_question(sid) if sid and d.get("status") not in ("busy", "waiting") else ""})
        except Exception:
            continue
    out.sort(key=lambda s: ({"waiting": 0, "busy": 2}.get(s["status"], 1 if s["question"] else 3), -s["since"]))
    return out


def label(s):
    """역할이 있으면 "[검수] 4c067a 세션 이름", 없으면 "세션 이름 #id". 이름은 세션끼리 메시지를 보낼 때의 주소라 늘 붙인다."""
    if s["role"]:
        return f"[{s['role']}] {s['ref'] or '#' + s['id']}" + (f" {s['title']}" if s["title"] else "")
    return f"{s['title'] or '(이름 없음)'} #{s['id']}"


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
    ap.add_argument("--sessions", action="store_true", help="열린 세션만 JSON 으로(git 을 안 본다 — 자주 불러도 가볍다)")
    ap.add_argument("--all", action="store_true", help="손댈 것 없는 프로젝트도 자세히")
    a = ap.parse_args()

    sess = open_sessions()
    if a.sessions:
        print(json.dumps({"sessions": sess}, ensure_ascii=False))
        return 0
    roots = [str(M.HARNESS)] + [p for p in M.registered() if Path(p).resolve() != M.HARNESS.resolve()]
    with ThreadPoolExecutor(max_workers=8) as ex:
        rows = list(ex.map(lambda p: look(p, a.fast), roots))
    for d in rows:
        d["sessions"] = [s for s in sess if s["path"] == str(Path(d["path"]).resolve())]
    rows.sort(key=lambda d: (not d["todo"], d.get("last_date", "") and -int(d["last_date"].replace("-", ""))))

    if a.json:
        print(json.dumps({"projects": rows, "sessions": sess}, ensure_ascii=False, indent=1))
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
            mark = {"busy": "▶", "waiting": "⚠"}
            print("    열린 세션: " + " · ".join((mark.get(s["status"], "") + " " + label(s)).strip() for s in d["sessions"]))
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
