#!/usr/bin/env bash
# Magpie trên máy ảo: nơi giữ tài khoản nhà cung cấp mô hình, Trợ lý của cả hai bản gọi qua đó.
#   deploy/magpie.sh install              cài hoặc cập nhật (dùng đúng bản magpie đang có trên máy này)
#   deploy/magpie.sh login                đăng nhập tài khoản Kilo: in ra một đường dẫn để mở trong trình duyệt
#   deploy/magpie.sh open                 mở trang quản lý để đăng nhập tài khoản; Ctrl+C để đóng
#   deploy/magpie.sh models [chữ]         các mô hình đang gọi được
#   deploy/magpie.sh use <chính> <dự phòng>   thử hai mô hình rồi cho Trợ lý dùng chúng
set -euo pipefail

ZONE=asia-southeast1-b
VM=p069-vm
LOCAL_PORT="${LOCAL_PORT:-3431}"
cd "$(dirname "${BASH_SOURCE[0]}")"
vm() { gcloud compute ssh "$VM" --zone "$ZONE" --quiet --command "$1"; }

case "${1:-}" in
  install)
    gcloud compute scp --zone "$ZONE" --quiet --compress "$(readlink -f "$(command -v magpie)")" "$VM:/tmp/magpie.new"
    gcloud compute scp --zone "$ZONE" --quiet magpie.service "$VM:/tmp/magpie.service"
    vm 'set -e
sudo install -m 755 /tmp/magpie.new /usr/local/bin/magpie
sudo install -m 644 /tmp/magpie.service /etc/systemd/system/magpie.service
rm -f /tmp/magpie.new /tmp/magpie.service
id magpie >/dev/null 2>&1 || sudo useradd --system --create-home --home-dir /var/lib/magpie --shell /usr/sbin/nologin magpie
sudo test -f /etc/magpie.env || printf "MAGPIE_WEB_KEY=%s\n" "$(openssl rand -hex 24)" | sudo install -m 600 /dev/stdin /etc/magpie.env
sudo systemctl daemon-reload; sudo systemctl enable magpie; sudo systemctl restart magpie; sleep 5
cd /; M="sudo -u magpie env HOME=/var/lib/magpie /usr/local/bin/magpie"
$M plugin add workbuddy; $M plugin add opencode-kilo-auth
grep -q "^MAGPIE_KEY=" ~/p069/.env.prod || {
  key="$($M gateway-key add tro-ly | grep -oE "[A-Za-z0-9_.-]{24,}" | tail -1)"; [ -n "$key" ]
  echo "MAGPIE_KEY=$key" >>~/p069/.env.prod
}
systemctl is-active magpie'
    ;;
  login)
    gcloud compute ssh "$VM" --zone "$ZONE" --quiet -- -t 'cd /; sudo -u magpie env HOME=/var/lib/magpie /usr/local/bin/magpie plugin login kilo 1 --no-open'
    ;;
  open)
    KEY="$(vm 'sudo sed -n "s/^MAGPIE_WEB_KEY=//p" /etc/magpie.env')"
    printf '\nMở trang này trong trình duyệt rồi đăng nhập tài khoản nhà cung cấp (đừng gửi đường dẫn cho ai):\n  http://127.0.0.1:%s/?k=%s\n\nCtrl+C để đóng.\n' "$LOCAL_PORT" "$KEY"
    gcloud compute ssh "$VM" --zone "$ZONE" --quiet -- -N -o ExitOnForwardFailure=yes -L "127.0.0.1:$LOCAL_PORT:127.0.0.1:3430"
    ;;
  models)
    vm '. ~/p069/.env.prod; curl -sS -H "Authorization: Bearer $MAGPIE_KEY" http://172.17.0.1:3425/v1/models' |
      python3 -c 'import json,sys; [print(m["id"]) for m in json.load(sys.stdin)["data"] if (sys.argv[1:] or [""])[0] in m["id"]]' "${2:-}"
    ;;
  use)
    MODEL="${2:?thiếu mô hình chính}" FALLBACK="${3:?thiếu mô hình dự phòng}"
    [[ "$MODEL$FALLBACK" =~ ^[A-Za-z0-9._:/@-]+$ ]] || { echo "tên mô hình lạ" >&2; exit 1; }
    IP="$(gcloud compute addresses describe p069-ip --region "${ZONE%-*}" --format 'value(address)')"
    SITE="${IP//./-}.sslip.io"
    vm "set -e; umask 077; cd ~/p069; . ./.env.prod
for m in '$MODEL' '$FALLBACK'; do
  code=\$(curl -s -m 60 -o /tmp/magpie-thu -w '%{http_code}' -H \"Authorization: Bearer \$MAGPIE_KEY\" -H 'Content-Type: application/json' \
    -d \"{\\\"model\\\":\\\"\$m\\\",\\\"reasoning_effort\\\":\\\"none\\\",\\\"messages\\\":[{\\\"role\\\":\\\"user\\\",\\\"content\\\":\\\"chào\\\"}]}\" http://172.17.0.1:3425/v1/chat/completions) || true
  [ \"\$code\" = 200 ] || { echo \"\$m không trả lời (HTTP \$code), giữ nguyên cấu hình cũ:\" >&2; head -c 300 /tmp/magpie-thu >&2; rm -f /tmp/magpie-thu; exit 1; }
  echo \"\$m trả lời được\"
done
rm -f /tmp/magpie-thu
grep -vE '^(LLM_BASE_URL|OPENAI_API_KEY|SCHOOL_OPENAI_API_KEY|MODEL|MODEL_FALLBACK)=' .env.prod >.env.new
printf 'LLM_BASE_URL=http://host.docker.internal:3425/v1\nOPENAI_API_KEY=%s\nSCHOOL_OPENAI_API_KEY=%s\nMODEL=%s\nMODEL_FALLBACK=%s\n' \"\$MAGPIE_KEY\" \"\$MAGPIE_KEY\" '$MODEL' '$FALLBACK' >>.env.new
mv .env.new .env.prod
sudo SITE=$SITE SCHOOL_SITE=truong-$SITE docker compose -f app/deploy/compose.prod.yml --env-file .env.prod up -d backend school"
    ;;
  *)
    sed -n '2,7p' "$(basename "${BASH_SOURCE[0]}")"
    exit 1
    ;;
esac
