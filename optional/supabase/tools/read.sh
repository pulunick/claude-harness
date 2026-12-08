#!/usr/bin/env bash
# 운영 DB 읽기 전용 조회 — supabase 모듈 공용 파일(하네스 소유, 고칠 일은 하네스에서). 규칙: docs/supabase-ops.md
#
#   tools/ops/read.sh "<SQL>"       SQL 앞에 `set transaction read only;`를 붙여 `supabase db query --linked`로 보낸다
#   tools/ops/read.sh <이름>         tools/ops/queries/<이름>.sql (프로젝트 소유, 건수·집계만)
#   tools/ops/read.sh tables         supabase inspect db table-stats --linked
#   tools/ops/read.sh --list         이름 목록
#   tools/ops/read.sh --dry-run ...  보내지 않고 보낼 SQL만 출력(검사는 그대로)
#
# 막는 것(보내기 전에 거부): 문장 첫 단어가 commit·rollback·begin·start·end·set·reset·abort·savepoint·
# release·prepare·do·call·copy·listen·notify·unlisten 인 문장, 주석(-- /* — 검사를 숨길 수 있어서),
# set_config 로 read_only 설정·dblink 언급. 읽기 전용 트랜잭션을 끝내고 쓰는 길을 막는 장치이지 공격 방어가 아니다.
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
qdir="$here/queries"
dry=0
if [ "${1:-}" = "--dry-run" ]; then dry=1; shift; fi
arg="${1:-}"

list() {
  echo "이름: tables$( [ -d "$qdir" ] && for f in "$qdir"/*.sql; do [ -e "$f" ] && printf ' · %s' "$(basename "$f" .sql)"; done )"
}

if [ -z "$arg" ] || [ $# -gt 1 ]; then
  sed -n '2,8p' "$0" | sed 's/^# \{0,1\}//'
  list
  exit 2
fi
if [ "$arg" = "--list" ]; then list; exit 0; fi

if [ "$arg" = "tables" ]; then
  [ $dry = 1 ] && { echo "supabase inspect db table-stats --linked"; exit 0; }
  exec supabase inspect db table-stats --linked
fi

if printf '%s' "$arg" | grep -Eq '^[A-Za-z0-9_-]+$'; then
  f="$qdir/$arg.sql"
  if [ ! -f "$f" ]; then echo "[read.sh] 이름 '$arg' 없음 — tools/ops/queries/$arg.sql" >&2; list >&2; exit 2; fi
  # 이름 쿼리 파일은 줄 전체 주석(--로 시작하는 줄)만 허용한다
  sql="$(grep -Ev '^[[:space:]]*--' "$f")"
else
  sql="$arg"
fi

# 검사: SQL을 ;로 모두 쪼개 각 조각의 첫 단어를 본다(문자열 안의 ;도 쪼개므로 실제 문장 경계를 빠짐없이 포함 — 오탐은 있어도 놓침은 없음)
reason="$(SQL="$sql" python3 - <<'PY'
import os, re
s = os.environ["SQL"]
low = s.lower()
bad = {"commit", "rollback", "begin", "start", "end", "set", "reset", "abort", "savepoint", "release",
       "prepare", "do", "call", "copy", "listen", "notify", "unlisten"}
if "--" in s or "/*" in s:
    print("주석(-- 또는 /*)이 있음 — 주석을 빼고 보낸다"); raise SystemExit
if "dblink" in low:
    print("'dblink' 언급 — 다른 연결로 쓰는 길이라 막는다"); raise SystemExit
if "set_config" in low and "read_only" in low:
    print("set_config 로 read_only 를 건드림 — 읽기 전용 해제 시도로 본다"); raise SystemExit
for part in s.split(";"):
    m = re.match(r"\s*([A-Za-z_]+)", part)
    if m and m.group(1).lower() in bad:
        print(f"문장 첫 단어 '{m.group(1)}' — 트랜잭션·세션 제어는 읽기 도구에서 막는다(쓰기는 docs/supabase-ops.md 4절 절차)"); raise SystemExit
if not s.strip().strip(";").strip():
    print("빈 SQL")
PY
)"
if [ -n "$reason" ]; then echo "[read.sh] 거부: $reason" >&2; exit 3; fi

full="set transaction read only; $sql"
if [ $dry = 1 ]; then printf '%s\n' "$full"; exit 0; fi
ref="$(cat supabase/.temp/project-ref 2>/dev/null || echo '?')"
echo "[read.sh] 읽기 전용 · linked 프로젝트 $ref" >&2
exec supabase db query --linked "$full"
