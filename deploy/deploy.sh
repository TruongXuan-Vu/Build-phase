#!/usr/bin/env bash
# Đưa một tag lên máy ảo GCE: deploy/deploy.sh v1.0.0
# Chạy lại an toàn: máy ảo, IP, firewall, bí mật và dữ liệu đã có thì giữ nguyên.
# Bí mật sinh trên máy ảo (~/p069/.env.prod), không đi qua máy này.
#
# Xóa hết (MẤT CẢ DỮ LIỆU CỦA TRƯỜNG, hết tính phí):
#   gcloud compute instances delete p069-vm --zone asia-southeast1-b
#   gcloud compute addresses delete p069-ip --region asia-southeast1
#   gcloud compute firewall-rules delete p069-web
set -euo pipefail

TAG="${1:?thiếu tag, ví dụ: deploy/deploy.sh v1.0.0}"
REGION=asia-southeast1
ZONE=asia-southeast1-b
VM=p069-vm
cd "$(dirname "${BASH_SOURCE[0]}")/.."
git rev-parse --verify --quiet "refs/tags/$TAG" >/dev/null || { echo "không có tag $TAG" >&2; exit 1; }

vm() { gcloud compute ssh "$VM" --zone "$ZONE" --quiet --command "$1"; }

gcloud compute addresses describe p069-ip --region "$REGION" >/dev/null 2>&1 ||
  gcloud compute addresses create p069-ip --region "$REGION"
gcloud compute firewall-rules describe p069-web >/dev/null 2>&1 ||
  gcloud compute firewall-rules create p069-web --allow tcp:80,tcp:443 --target-tags p069-web
IP="$(gcloud compute addresses describe p069-ip --region "$REGION" --format 'value(address)')"
SITE="${IP//./-}.sslip.io"
SCHOOL_SITE="truong-$SITE"
gcloud compute instances describe "$VM" --zone "$ZONE" >/dev/null 2>&1 ||
  gcloud compute instances create "$VM" --zone "$ZONE" --machine-type e2-small --address "$IP" --tags p069-web \
    --image-family debian-12 --image-project debian-cloud --boot-disk-size 20GB --boot-disk-type pd-balanced \
    --no-service-account --no-scopes

for _ in $(seq 30); do vm true >/dev/null 2>&1 && break; sleep 5; done

vm 'set -e
command -v docker >/dev/null || curl -fsSL https://get.docker.com | sudo sh
[ -f /swapfile ] || { sudo fallocate -l 2G /swapfile; sudo chmod 600 /swapfile; sudo mkswap /swapfile; echo "/swapfile none swap sw 0 0" | sudo tee -a /etc/fstab; sudo swapon -a; }
mkdir -p ~/p069
umask 077; touch ~/p069/.env.prod
for k in POSTGRES_PASSWORD JWT_SECRET SCHOOL_POSTGRES_PASSWORD SCHOOL_JWT_SECRET; do
  grep -q "^$k=" ~/p069/.env.prod || echo "$k=$(openssl rand -hex 32)" >>~/p069/.env.prod
done'

git archive "$TAG" | vm 'rm -rf ~/p069/app.new && mkdir ~/p069/app.new && tar -x -C ~/p069/app.new'
vm "set -e
cd ~/p069 && rm -rf app && mv app.new app
sudo SITE=$SITE SCHOOL_SITE=$SCHOOL_SITE docker compose -f app/deploy/compose.prod.yml --env-file .env.prod up -d --build --remove-orphans
sudo docker image prune -f >/dev/null"

for site in "$SITE" "$SCHOOL_SITE"; do
  for _ in $(seq 60); do curl -fsS -o /dev/null "https://$site/health" 2>/dev/null && break; sleep 5; done
  curl -fsS "https://$site/health"
  printf '\n%s đang chạy ở https://%s\n' "$TAG" "$site"
done
