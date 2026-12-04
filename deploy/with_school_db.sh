#!/usr/bin/env bash
# Chạy một script trên database THẬT của trường qua đường hầm SSH; file tên và mật khẩu chỉ nằm trên máy này.
#   deploy/with_school_db.sh scripts/seed_school.py data/school_<ngày>.json      nạp JSON của scripts/import_school.py
#   deploy/with_school_db.sh scripts/add_admin.py --email quantri@demo.vn --name "Quản trị"
set -euo pipefail

[ $# -gt 0 ] || { echo "thiếu script cần chạy" >&2; exit 1; }
ZONE=asia-southeast1-b
VM=p069-vm
PORT="${TUNNEL_PORT:-5599}"
cd "$(dirname "${BASH_SOURCE[0]}")/.."
PYTHON="${PYTHON:-.venv/bin/python}"

vm() { gcloud compute ssh "$VM" --zone "$ZONE" --quiet --command "$1" 2>/dev/null; }
DB_IP="$(vm "sudo docker inspect p069-school-db-1 -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}'")"
PASSWORD="$(vm 'sed -n "s/^SCHOOL_POSTGRES_PASSWORD=//p" ~/p069/.env.prod')"

gcloud compute ssh "$VM" --zone "$ZONE" --quiet -- -N -o ExitOnForwardFailure=yes -L "127.0.0.1:$PORT:$DB_IP:5432" 2>/dev/null &
TUNNEL=$!
trap 'pkill -P $TUNNEL 2>/dev/null || true; kill $TUNNEL 2>/dev/null || true' EXIT
for _ in $(seq 30); do (exec 3<>"/dev/tcp/127.0.0.1/$PORT") 2>/dev/null && break; sleep 1; done

umask 077
DATABASE_URL="postgresql+psycopg://p069:$PASSWORD@127.0.0.1:$PORT/p069" "$PYTHON" "$@"
