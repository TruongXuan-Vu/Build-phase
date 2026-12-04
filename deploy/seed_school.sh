#!/usr/bin/env bash
# Nạp dữ liệu THẬT (JSON của scripts/import_school.py) vào bản của trường trên máy ảo: deploy/seed_school.sh data/school_<ngày>.json
# Đi qua đường hầm SSH: file JSON và file mật khẩu chỉ nằm trên máy này. Chạy lại an toàn, xem scripts/seed_school.py.
set -euo pipefail

JSON="${1:?thiếu file JSON}"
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
DATABASE_URL="postgresql+psycopg://p069:$PASSWORD@127.0.0.1:$PORT/p069" "$PYTHON" scripts/seed_school.py "$JSON"
