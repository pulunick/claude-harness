"""도구 호출 검사 훅 견본 — 같은 실수가 메모·규칙이 있는데도 다시 나올 때, 메모를 더 쓰지 말고 이걸로 막는다.
원본: pb-ai-video tools/harness/gen_gate.py (2026-12-09, 영상 이어 만들기에 인물 기준 사진을 빠뜨린 일).

쓰는 법: tools/harness/<이름>_gate.py 로 복사 → 아래 '고칠 곳' 세 군데 → settings.json 에 PreToolUse 훅 등록(README).
PreToolUse 훅: stdin = {"tool_name", "tool_input", ...} · 막을 때 exit 2 + 이유(stderr, Claude 가 읽고 고쳐서 다시 부른다)
"""
import json
import sys

# ── 고칠 곳 1: 사용자가 대화창에서 허락한 예외를 표시하는 말머리. 허락 없이 붙이지 않는다는 규칙을 CLAUDE.md 에 같이 적는다
ALLOW_MARK = "[예외허락]"


def problems(tool_name, tool_input):
    """── 고칠 곳 2: 규칙 위반을 찾아 사유 목록으로 돌려준다. 빈 목록이면 통과.
    예(gen_gate): 생성 요청의 medias 에 인물 사진 role 이 하나도 없으면 위반."""
    bad = []
    for req in requests(tool_input):
        if marked(req):
            continue
        roles = {m.get("role") for m in (req.get("medias") or []) if isinstance(m, dict)}
        if not roles & {"image_references", "start_image", "end_image", "image"}:
            bad.append(f"{req.get('model') or '?'}: 기준 사진 없음")
    return bad


def requests(x):
    """입력 안에서 검사할 요청 dict 를 모두 찾는다(batch 도구는 목록 안에 들어 있다). ── 고칠 곳 3: 알아보는 키"""
    if isinstance(x, dict):
        if "prompt" in x or "medias" in x:
            yield x
            return
        for v in x.values():
            yield from requests(v)
    elif isinstance(x, list):
        for v in x:
            yield from requests(v)


def marked(req):
    text = req.get("prompt")
    return isinstance(text, str) and text.lstrip().startswith(ALLOW_MARK)


def main():
    try:
        d = json.load(sys.stdin)
    except Exception:
        return 0  # 입력을 못 읽으면 막지 않는다(막아야 안전한 규칙이면 2 로 바꾼다)
    bad = problems(d.get("tool_name", ""), d.get("tool_input") or {})
    if bad:
        print("[검사] 막음 — " + "; ".join(bad) + "\n"
              "규칙대로 고쳐서 다시 부르세요. 예외가 필요하면 대화창에서 사용자 허락을 받은 뒤 "
              f"지시문 맨 앞에 {ALLOW_MARK} 을 붙이세요.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
