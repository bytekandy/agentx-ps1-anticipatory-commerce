#!/bin/bash
# Boot script for the EC2 instance (Ubuntu 24.04, cloud-init runs it once as root).
# deploy.sh fills in __REPO__ and __BRANCH__. Log: /var/log/agentx-setup.log
set -euxo pipefail
exec > >(tee -a /var/log/agentx-setup.log) 2>&1

REPO="__REPO__"
BRANCH="__BRANCH__"
DOMAIN="__DOMAIN__"
APP=/opt/agentx/app

export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get install -y git python3-venv caddy

# The app runs as its own unprivileged user.
id agentx >/dev/null 2>&1 || useradd --system --create-home --home-dir /opt/agentx --shell /usr/sbin/nologin agentx
sudo -u agentx git clone --depth 1 --branch "$BRANCH" "$REPO" "$APP"
sudo -u agentx python3 -m venv "$APP/backend/.venv"
sudo -u agentx "$APP/backend/.venv/bin/pip" install --quiet -r "$APP/backend/requirements-server.txt"

# The server listens on this machine only; Caddy is the one public entry point (HTTPS).
cat > /etc/systemd/system/agentx.service <<UNIT
[Unit]
Description=AgentX PS1 stream server
After=network-online.target
Wants=network-online.target

[Service]
User=agentx
WorkingDirectory=$APP/backend
ExecStart=$APP/backend/.venv/bin/python -m server --host 127.0.0.1 --port 8765 --static ../frontend
Restart=always
RestartSec=2
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
PrivateTmp=true
ReadWritePaths=/opt/agentx

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable --now agentx

# A free hostname for this IP (sslip.io), so Caddy can get a Let's Encrypt certificate.
# HTTPS matters: browsers only allow the microphone on secure pages.
TOKEN=$(curl -s -X PUT http://169.254.169.254/latest/api/token -H "X-aws-ec2-metadata-token-ttl-seconds: 300")
IP=$(curl -s -H "X-aws-ec2-metadata-token: $TOKEN" http://169.254.169.254/latest/meta-data/public-ipv4)
HOST="${IP//./-}.sslip.io"
SITES="$HOST"
[ -n "$DOMAIN" ] && SITES="$DOMAIN, $HOST"

cat > /etc/caddy/Caddyfile <<CADDY
$SITES {
	encode gzip
	request_body {
		max_size 6MB
	}
	reverse_proxy 127.0.0.1:8765
}
CADDY
systemctl restart caddy

echo "AGENTX READY https://$HOST"
