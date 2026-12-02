#!/usr/bin/env bash
# Chạy cả hệ thống trên máy cá nhân: Postgres, migration, dữ liệu mẫu, API và giao diện v2. Ctrl+C dừng API và giao diện.
#
#   scripts/dev.sh              API ở 127.0.0.1:8000, giao diện ở http://localhost:5273
#   scripts/dev.sh --api-only   chỉ API
#
# Đổi được bằng biến môi trường: API_PORT, UI_PORT, DB_PORT, DB_NAME (mặc định p069_v2), PYTHON (mặc định .venv/bin/python).
# Cấu hình LLM lấy từ .env như cũ; script không sửa .env.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
UI_DIR="$ROOT/prototype/ui-v2"
PYTHON="${PYTHON:-$ROOT/.venv/bin/python}"
DB_PORT="${DB_PORT:-5432}"
DB_NAME="${DB_NAME:-p069_v2}"
export API_PORT="${API_PORT:-8000}"
UI_PORT="${UI_PORT:-5273}"
API_URL="http://127.0.0.1:$API_PORT"
API_PID=""
UI_PID=""

say() { printf '==> %s\n' "$*"; }
die() {
  printf 'Lỗi: %s\n' "$*" >&2
  exit 1
}

listeners() {
  if command -v ss >/dev/null; then
    ss -Hltnp "sport = :$1"
  elif command -v lsof >/dev/null; then
    lsof -nP -iTCP:"$1" -sTCP:LISTEN | tail -n +2 | awk '{print "pid=" $2}' || true
  elif (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null; then
    echo "?"
  fi
}

require_free_port() {
  local found pid owner
  found="$(listeners "$1")"
  [ -z "$found" ] && return
  pid="$(printf '%s\n' "$found" | sed -n 's/.*pid=\([0-9]*\).*/\1/p' | head -n 1)"
  if [ -n "$pid" ]; then
    owner="tiến trình $pid: $(ps -o args= -p "$pid" | cut -c1-200)"
  else
    owner="chương trình của người dùng khác hoặc container (xem: docker ps)"
  fi
  die "cổng $1 ($2) đang được dùng bởi $owner
Hãy tự dừng chương trình đó, hoặc chọn cổng khác: $3=<cổng> scripts/dev.sh"
}

stop_all() {
  trap - EXIT INT TERM HUP
  local pid
  for pid in $UI_PID $API_PID; do kill "$pid" 2>/dev/null || true; done
  for pid in $UI_PID $API_PID; do wait "$pid" 2>/dev/null || true; done
  [ -z "$API_PID" ] || say "Đã dừng. Postgres vẫn chạy (docker compose stop db để tắt)."
}

database() {
  "$PYTHON" - "$1" "$DB_PORT" "$DB_NAME" <<'PY'
import sys

import psycopg
from psycopg import sql

action, port, name = sys.argv[1:]
try:
    conn = psycopg.connect(
        host="127.0.0.1", port=port, user="p069", password="p069", dbname="postgres", connect_timeout=3, autocommit=True
    )
except psycopg.OperationalError as exc:
    sys.exit(f"Postgres ở 127.0.0.1:{port} không nhận tài khoản p069: {exc}" if action == "create" else 1)
if action == "create" and not conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", [name]).fetchone():
    conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    print(f"    tạo mới database {name}")
PY
}

assistant_status() {
  "$PYTHON" - "$API_URL/health" <<'PY'
import json
import sys
import urllib.request

try:
    with urllib.request.urlopen(sys.argv[1], timeout=2) as r:
        health = json.load(r)
except OSError:
    sys.exit(1)
if health["agent_mode"] == "llm":
    print(f"BẬT ({health['llm_provider']}, model {health['model_generate']})")
else:
    print("TẮT (chưa có OPENAI_API_KEY trong .env; đơn, duyệt, phân công vẫn chạy)")
PY
}

WITH_UI=1
case "${1:-}" in
  "") ;;
  --api-only) WITH_UI="" ;;
  *) die "không hiểu tham số '$1' (chỉ có --api-only)" ;;
esac

cd "$ROOT"
[ "$DB_NAME" != "p069" ] || die "database p069 có thể đang giữ dữ liệu cũ; hãy dùng DB_NAME khác (mặc định p069_v2)"
[ -x "$PYTHON" ] || die "chưa có $PYTHON. Tạo môi trường: python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt"
require_free_port "$API_PORT" "API" API_PORT
if [ -n "$WITH_UI" ]; then
  command -v npm >/dev/null || die "chưa có npm (cần Node.js 22 trở lên để chạy giao diện)"
  require_free_port "$UI_PORT" "giao diện" UI_PORT
fi

say "Postgres ở 127.0.0.1:$DB_PORT"
if [ -z "$(listeners "$DB_PORT")" ]; then
  [ "$DB_PORT" = 5432 ] || die "không có Postgres nào ở cổng $DB_PORT (docker-compose.yml chỉ mở cổng 5432)"
  command -v docker >/dev/null || die "chưa có Docker để chạy Postgres"
  docker compose up -d --wait db
fi
database create

export DATABASE_URL="postgresql+psycopg://p069:p069@127.0.0.1:$DB_PORT/$DB_NAME"
say "Migration và dữ liệu mẫu ($DB_NAME)"
"$PYTHON" -m alembic upgrade head
"$PYTHON" scripts/seed_local_demo.py

if [ -n "$WITH_UI" ] && [ ! "$UI_DIR/node_modules/.package-lock.json" -nt "$UI_DIR/package-lock.json" ]; then
  say "Cài thư viện giao diện"
  npm --prefix "$UI_DIR" ci --no-audit --no-fund
fi

trap stop_all EXIT
trap 'exit 130' INT
trap 'exit 143' TERM HUP

say "API ở $API_URL"
"$PYTHON" -m uvicorn src.main:app --host 127.0.0.1 --port "$API_PORT" --timeout-graceful-shutdown 3 &
API_PID=$!
ASSISTANT=""
for _ in $(seq 60); do
  kill -0 "$API_PID" 2>/dev/null || die "API dừng lúc khởi động, xem lỗi ở trên"
  ASSISTANT="$(assistant_status)" && break
  sleep 1
done
[ -n "$ASSISTANT" ] || die "API không trả lời $API_URL/health sau 60 giây"

if [ -n "$WITH_UI" ]; then
  say "Giao diện ở http://localhost:$UI_PORT"
  (cd "$UI_DIR" && exec ./node_modules/.bin/vite --port "$UI_PORT" --strictPort --clearScreen false) &
  UI_PID=$!
  for _ in $(seq 30); do
    kill -0 "$UI_PID" 2>/dev/null || die "giao diện dừng lúc khởi động, xem lỗi ở trên"
    [ -z "$(listeners "$UI_PORT")" ] || break
    sleep 1
  done
fi

printf '\n'
[ -z "$WITH_UI" ] || printf '  Mở            http://localhost:%s\n' "$UI_PORT"
cat <<TXT
  API           $API_URL/docs
  Trợ lý        $ASSISTANT
  Đăng nhập     mật khẩu chung: dev-only-password
                teacher@demo.vn     giáo viên Ngữ văn
                dept_head@demo.vn   tổ trưởng Ngữ văn
                bgh@demo.vn         phó hiệu trưởng (duyệt đơn)
                principal@demo.vn   hiệu trưởng (duyệt đơn)
                admin@demo.vn       quản trị dữ liệu
                gv01@demo.vn ... gv42@demo.vn   giáo viên khác (gv07@ là tổ trưởng Toán)
  Dừng          Ctrl+C

TXT

while kill -0 "$API_PID" 2>/dev/null && { [ -z "$UI_PID" ] || kill -0 "$UI_PID" 2>/dev/null; }; do
  sleep 1
done
die "một trong hai tiến trình đã tự dừng, xem lỗi ở trên"
