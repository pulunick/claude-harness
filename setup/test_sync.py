#!/usr/bin/env python3
"""sync.py 회귀 시험 — 전파 규칙이나 --check 를 고친 뒤 돌린다. 실패가 있으면 종료코드 1.

    python3 setup/test_sync.py

임시 폴더에 이 하네스의 사본(커밋 안 된 수정 포함)과 가짜 HOME 을 만들어 거기서만 돌린다.
실제 등록 목록(~/.claude/harness-projects.txt)과 등록된 프로젝트는 건드리지 않는다. 표준 라이브러리만, 맥·리눅스용.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HARNESS = Path(__file__).resolve().parent.parent
CP = ".claude/commands/checkpoint.md"
bad = []
count = 0


def ok(name, cond, detail=""):
    global count
    count += 1
    if not cond:
        bad.append(f"{name}" + (f"  ← {detail.strip()[:400]!r}" if detail else ""))


class Box:
    def __init__(self, tmp):
        self.tmp = Path(tmp).resolve()
        self.h, self.home = self.tmp / "harness", self.tmp / "home"
        (self.home / ".claude").mkdir(parents=True)
        self.env = {**os.environ, "HOME": str(self.home), "USERPROFILE": str(self.home), "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull,
                    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
        for k in ("CLAUDE_PROJECT_DIR", "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
            self.env.pop(k, None)
        names = subprocess.run(["git", "-C", str(HARNESS), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                               capture_output=True, check=True).stdout.decode().split("\0")
        self.files = [n for n in names if n and (HARNESS / n).is_file()]
        for n in self.files:
            (self.h / n).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(HARNESS / n, self.h / n)
        self.git("init", "-q", "-b", "main")
        self.commit("첫 커밋", *self.files)

    def git(self, *a):
        return subprocess.run(["git", "-C", str(self.h), *a], capture_output=True, text=True, env=self.env, check=True).stdout.strip()

    def commit(self, msg, *files):
        for i in range(0, len(files), 200):
            self.git("add", "-f", "--", *files[i:i + 200])
        self.git("commit", "-q", "-m", msg)
        return self.git("rev-parse", "HEAD")

    def edit_template(self, text):
        p = self.h / CP
        p.write_text(p.read_text(encoding="utf-8") + text, encoding="utf-8")
        return self.commit("커맨드 수정", CP)

    def sync(self, *a, stdin="", timeout=30):
        r = subprocess.run([sys.executable, "-B", str(self.h / "setup/sync.py"), *map(str, a)], input=stdin,
                           capture_output=True, text=True, env=self.env, timeout=timeout)
        return r.returncode, r.stdout + r.stderr

    def project(self, name):
        root = self.tmp / name
        rc, out = self.sync("init", root, "--profile", "solo", "--bare")
        ok(f"init {name}", rc == 0 and (root / CP).exists(), out)
        return root


def manifest(root, **change):
    p = root / ".claude/harness.json"
    m = json.loads(p.read_text(encoding="utf-8"))
    if change:
        m.update(change)
        p.write_text(json.dumps(m, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return m


def case_check_base(b):
    p = b.project("공백 든 이름")  # 안내 명령을 그대로 붙여 넣어도 돌아야 한다. 이름이 안내 문구와 겹치면 아래 검사가 늘 참이 된다
    good = manifest(p)["commit"]
    rc, out = b.sync("--check", p)
    ok("최신이면 침묵", rc == 0 and out == "", out)
    for label, commit, word in (("빈 기준 커밋", "", "비어 있음"), ("없는 기준 커밋", "0" * 40, "못 찾음(0000000)")):
        manifest(p, commit=commit)
        rc, out = b.sync("--check", p)
        ok(f"{label}: 알린다", rc == 0 and "기준 커밋" in out and word in out and str(p) in out, out)
        r = subprocess.run(["sh", "-c", out.split("→ ", 1)[-1]], capture_output=True, text=True, env=b.env)
        ok(f"{label}: 안내대로 sync 하면 풀린다", r.returncode == 0 and manifest(p)["commit"] == good, r.stdout + r.stderr)
        rc, out = b.sync("--check", p)
        ok(f"{label}: 푼 뒤 침묵", out == "", out)
    mf = p / ".claude/harness.json"
    keep = mf.read_text(encoding="utf-8")
    mf.write_text("{", encoding="utf-8")
    rc, out = b.sync("--check", p)
    ok("깨진 harness.json: 훅은 막지 않고(0) 알린다", rc == 0 and "점검 실패" in out and "Traceback" not in out, out)
    (p / ".claude/STATE.md").write_text("가" * 20001, encoding="utf-8")
    ok("한 점검이 실패해도 다음 점검은 한다", b.sync("--check", p)[1].count("[하네스]") == 2)
    (p / ".claude/STATE.md").unlink()
    mf.write_text(keep, encoding="utf-8")
    plain = b.tmp / "하네스 아님"
    (plain / ".claude").mkdir(parents=True)
    (plain / ".claude/STATE.md").write_text("가" * 30000, encoding="utf-8")
    rc, out = b.sync("--check", plain)
    ok("하네스를 안 쓰는 폴더: 침묵", rc == 0 and out == "", out)


def case_check_state(b):
    p = b.project("상태")
    st = p / ".claude/STATE.md"
    lines = lambda n: ("가" * 99 + "\n") * (n // 100)  # noqa: E731  한 줄 100자(줄바꿈 포함)
    st.write_text(lines(20000), encoding="utf-8")
    ok("STATE 20,000자: 침묵", b.sync("--check", p)[1] == "")
    st.write_text(lines(20000) + "가", encoding="utf-8")
    rc, out = b.sync("--check", p)
    ok("STATE 20,001자: 한 줄로 알린다", rc == 0 and "20,001자" in out and out.count("\n") == 1, out)
    st.write_text("가" * 1500 + "\n", encoding="utf-8")
    ok("한 줄 1,500자: 침묵", b.sync("--check", p)[1] == "")
    st.write_text("가" * 1501 + "\n", encoding="utf-8")
    rc, out = b.sync("--check", p)
    ok("한 줄 1,501자: 알린다", rc == 0 and "1,500자" in out, out)
    ok("압축 뒤에는 되풀이하지 않는다", b.sync("--check", p, stdin='{"source": "compact"}')[1] == "")
    ok("새로 시작할 때는 알린다", "1,500자" in b.sync("--check", p, stdin='{"source": "startup"}')[1])
    ok("stdin 이 JSON 이 아니어도 알린다", "1,500자" in b.sync("--check", p, stdin="엉뚱한 글")[1])
    # stdin 을 열어 둔 채 아무것도 안 주는 호출에서 멈추지 않는다
    pr = subprocess.Popen([sys.executable, "-B", str(b.h / "setup/sync.py"), "--check", str(p)], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, text=True, env=b.env)
    try:
        pr.wait(timeout=15)
        ok("stdin 이 열려 있어도 끝난다", "1,500자" in pr.stdout.read())
    except subprocess.TimeoutExpired:
        pr.kill()
        ok("stdin 이 열려 있어도 끝난다", False, "15초 안에 안 끝남")
    pr.stdin.close()
    st.unlink()
    ok("STATE 가 없으면 침묵", b.sync("--check", p)[1] == "")


def case_sync(b):
    first, broken, last = b.project("ㄱ손댐"), b.project("ㄴ깨짐"), b.project("ㄷ정상")
    old = manifest(last)["commit"]
    (first / CP).write_text("프로젝트에서 고침\n", encoding="utf-8")
    (broken / ".claude/settings.json").write_text("{", encoding="utf-8")
    new = b.edit_template("\n시험 한 줄\n")
    rc, out = b.sync("--check", last)
    ok("뒤처지면 알린다", rc == 0 and "1커밋 뒤" in out and "checkpoint.md" in out, out)
    (last / ".claude/STATE.md").write_text("가" * 20001, encoding="utf-8")
    ok("뒤처짐과 크기를 함께 알린다", b.sync("--check", last)[1].count("[하네스]") == 2)
    (last / ".claude/STATE.md").unlink()

    # 실제 훅 문자열 그대로(하네스 위치는 HOME 의 harness-home 에서 읽는다)
    hook = json.loads((last / ".claude/settings.json").read_text(encoding="utf-8"))["hooks"]["SessionStart"][0]["hooks"][0]["command"]
    r = subprocess.run(["sh", "-c", hook], input='{"source": "startup"}', capture_output=True, text=True,
                       env={**b.env, "CLAUDE_PROJECT_DIR": str(last)}, timeout=30)
    ok("설치된 훅이 그대로 돈다", r.returncode == 0 and "1커밋 뒤" in r.stdout, r.stdout + r.stderr)

    rc, out = b.sync("--all", "--dry-run")
    ok("dry-run 도 깨진 곳을 미리 알린다", rc not in (0, 2) and "ㄴ깨짐" in out, out)
    ok("dry-run 은 쓰지 않는다", manifest(last)["commit"] == old and "시험 한 줄" not in (last / CP).read_text(encoding="utf-8"), out)
    rc, out = b.sync("--all")
    ok("손댄 공용 파일은 덮지 않고 충돌로", "충돌" in out and (first / CP).read_text(encoding="utf-8") == "프로젝트에서 고침\n", out)
    ok("충돌이면 기준 커밋을 옮기지 않는다", manifest(first)["commit"] == old)
    ok("한 곳이 깨져도 뒤 프로젝트를 갱신한다", "시험 한 줄" in (last / CP).read_text(encoding="utf-8") and manifest(last)["commit"] == new, out)
    ok("깨진 곳을 이름으로 알리고 실패로 끝난다", rc not in (0, 2) and "실패" in out and "ㄴ깨짐" in out and "Traceback" not in out, out)
    ok("건너뛴 곳은 아무것도 안 바꿨다", "시험 한 줄" not in (broken / CP).read_text(encoding="utf-8") and manifest(broken)["commit"] == old)
    (broken / ".claude/settings.json").write_text("{}\n", encoding="utf-8")
    rc, out = b.sync(broken)
    ok("고친 뒤 다시 받으면 정상", rc == 0 and manifest(broken)["commit"] == new, out)
    rc, out = b.sync(first, "--force")
    ok("--force 는 덮는다", rc == 0 and "시험 한 줄" in (first / CP).read_text(encoding="utf-8"), out)
    rc, out = b.sync("--all")
    ok("모두 최신이면 조용히 0", rc == 0 and out == "", out)

    (b.h / "README.md").write_text("받지 않는 파일\n", encoding="utf-8")
    b.commit("무관한 커밋", "README.md")
    b.sync("--all")
    ok("받지 않는 파일만 바뀌면 침묵하고 기준도 그대로", b.sync("--check", last)[1] == "" and manifest(last)["commit"] == new)
    keep = (b.h / CP).read_text(encoding="utf-8")
    b.edit_template("되돌릴 줄\n")
    (b.h / CP).write_text(keep, encoding="utf-8")
    b.commit("되돌림", CP)
    ok("고쳤다가 되돌린 커밋이면 침묵", b.sync("--check", last)[1] == "", b.sync("--check", last)[1])
    b.edit_template("또 한 줄\n")
    rc, out = b.sync("--check", last)
    ok("받지 않는 파일의 커밋은 세지 않는다", "3커밋 뒤 (1파일" in out, out)  # 고침·되돌림·고침 (README 커밋은 빼고)

    (b.h / CP).write_text("미커밋\n", encoding="utf-8")
    rc, out = b.sync("--all")
    ok("하네스에 미커밋이 있으면 멈춘다", rc != 0 and "커밋 안 된 변경" in out, out)


def main():
    real = Path.home() / ".claude/harness-projects.txt"
    before = real.read_bytes() if real.exists() else None
    for case in (case_check_base, case_check_state, case_sync):
        with tempfile.TemporaryDirectory(prefix="harness-sync-") as tmp:
            try:
                case(Box(tmp))
            except Exception as e:
                ok(f"{case.__name__} 이 끝까지 돈다", False, f"{type(e).__name__}: {e}")
    ok("실제 등록 목록을 건드리지 않았다", (real.read_bytes() if real.exists() else None) == before)
    for x in bad:
        print("❌ " + x)
    print(f"== {count}건 중 실패 {len(bad)} ==")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
