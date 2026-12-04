#!/usr/bin/env bash
# Sao lưu database của trường trên máy ảo, giữ 14 ngày. deploy.sh đặt lịch chạy lúc 01:30 mỗi đêm; chạy tay: sudo ~/p069/app/deploy/backup.sh
# Khôi phục (GHI ĐÈ dữ liệu hiện tại):
#   sudo docker stop p069-school-1
#   sudo docker exec -i p069-school-db-1 pg_restore -U p069 -d p069 --clean --if-exists --single-transaction < /var/backups/p069/<tệp>.dump
#   sudo docker start p069-school-1
# Hỏng cả máy ảo: tạo lại ổ đĩa từ ảnh chụp hằng ngày (gcloud compute snapshots list).
set -euo pipefail

DIR=/var/backups/p069
umask 077
mkdir -p "$DIR"
OUT="$DIR/school-$(TZ=Asia/Ho_Chi_Minh date +%Y-%m-%d-%H%M).dump"
docker exec p069-school-db-1 pg_dump -U p069 -d p069 -Fc >"$OUT.tmp"
docker exec -i p069-school-db-1 pg_restore --list <"$OUT.tmp" >/dev/null
mv "$OUT.tmp" "$OUT"
find "$DIR" -name 'school-*.dump*' -mtime +14 -delete
echo "đã sao lưu $OUT ($(stat -c %s "$OUT") byte)"
