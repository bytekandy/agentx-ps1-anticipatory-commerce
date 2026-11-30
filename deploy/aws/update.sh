#!/bin/bash
# Ship the latest pushed code to the running instance: pull its branch and restart the server.
# SSH is open only to the deployer's address; this first allows this computer's current address
# (it can change, for example behind a VPN) and removes the older ones.   Usage: deploy/aws/update.sh
set -euo pipefail
REGION="${REGION:-ap-southeast-2}"
NAME="${NAME:-agentx-ps1}"
KEY_FILE="$HOME/.ssh/$NAME.pem"
aws() { command aws --region "$REGION" "$@"; }

IP=$(aws ec2 describe-instances --filters "Name=tag:Name,Values=$NAME" "Name=instance-state-name,Values=running" \
  --query 'Reservations[0].Instances[0].PublicIpAddress' --output text)
[ "$IP" = "None" ] && { echo "no running instance named $NAME"; exit 1; }
SG=$(aws ec2 describe-security-groups --filters "Name=group-name,Values=$NAME" --query 'SecurityGroups[0].GroupId' --output text)

MYIP=$(curl -s https://checkip.amazonaws.com)
for OLD in $(aws ec2 describe-security-groups --group-ids "$SG" \
    --query 'SecurityGroups[0].IpPermissions[?FromPort==`22`].IpRanges[].CidrIp' --output text); do
  [ "$OLD" = "$MYIP/32" ] && continue
  aws ec2 revoke-security-group-ingress --group-id "$SG" --protocol tcp --port 22 --cidr "$OLD" >/dev/null
done
aws ec2 authorize-security-group-ingress --group-id "$SG" --protocol tcp --port 22 --cidr "$MYIP/32" >/dev/null 2>&1 || true

ssh -i "$KEY_FILE" -o StrictHostKeyChecking=accept-new -o ConnectTimeout=20 "ubuntu@$IP" \
  'sudo -u agentx git -C /opt/agentx/app pull -q --ff-only &&
   sudo -u agentx /opt/agentx/app/backend/.venv/bin/pip install -q -r /opt/agentx/app/backend/requirements-server.txt &&
   sudo systemctl restart agentx && sleep 2 && systemctl is-active agentx &&
   sudo -u agentx git -C /opt/agentx/app log --oneline -1'
echo "updated https://${IP//./-}.sslip.io"
