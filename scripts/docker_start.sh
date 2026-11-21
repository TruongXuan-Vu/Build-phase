#!/bin/sh
# Khởi động container: migration (mặc định bật), seed DỮ LIỆU TỔNG HỢP nếu SEED_DEMO=1, rồi chạy API + frontend.
# Seed từ chối chạy khi APP_ENV=production (tài khoản mẫu có mật khẩu công khai trong repo).
set -e
cd /app
if [ "${RUN_MIGRATIONS:-1}" = "1" ]; then
  python -m alembic upgrade head
fi
if [ "${SEED_DEMO:-0}" = "1" ]; then
  python scripts/seed_dev_users.py
  python scripts/seed_demo_cases.py
fi
exec uvicorn src.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers --forwarded-allow-ips='*'
