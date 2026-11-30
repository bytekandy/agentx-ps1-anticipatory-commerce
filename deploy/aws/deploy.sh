#!/bin/bash
# Deploy the app to one EC2 instance with HTTPS.   Usage: deploy/aws/deploy.sh
# Settings (environment): REGION (ap-southeast-2), BRANCH (current git branch), INSTANCE_TYPE (t4g.small)
set -euo pipefail
cd "$(dirname "$0")"

REGION="${REGION:-ap-southeast-2}"
NAME="${NAME:-agentx-ps1}"
INSTANCE_TYPE="${INSTANCE_TYPE:-t4g.small}"
BRANCH="${BRANCH:-$(git rev-parse --abbrev-ref HEAD)}"
DOMAIN="${DOMAIN:-agentx.kairx.dev}"      # empty for none; its A record must point at the Elastic IP
REPO="${REPO:-https://github.com/bytekandy/agentx-ps1-anticipatory-commerce.git}"
KEY_FILE="$HOME/.ssh/$NAME.pem"
aws() { command aws --region "$REGION" "$@"; }

echo "region $REGION, branch $BRANCH, type $INSTANCE_TYPE"
git ls-remote --exit-code --heads "$REPO" "$BRANCH" >/dev/null || { echo "branch $BRANCH is not on GitHub: push it first"; exit 1; }

# An instance with this name already running? Then just print its address.
EXISTING=$(aws ec2 describe-instances --filters "Name=tag:Name,Values=$NAME" "Name=instance-state-name,Values=pending,running" \
  --query 'Reservations[].Instances[].InstanceId' --output text)
if [ -n "$EXISTING" ]; then
  IP=$(aws ec2 describe-instances --instance-ids "$EXISTING" --query 'Reservations[0].Instances[0].PublicIpAddress' --output text)
  echo "already running: $EXISTING   https://${IP//./-}.sslip.io"; exit 0
fi

# Key pair for SSH (kept in ~/.ssh, never in the repo).
if ! aws ec2 describe-key-pairs --key-names "$NAME" >/dev/null 2>&1; then
  umask 077; aws ec2 create-key-pair --key-name "$NAME" --key-type ed25519 --query KeyMaterial --output text > "$KEY_FILE"
  echo "SSH key saved to $KEY_FILE"
fi

# Firewall: web open to everyone, SSH only from this computer's address.
VPC=$(aws ec2 describe-vpcs --filters Name=isDefault,Values=true --query 'Vpcs[0].VpcId' --output text)
SG=$(aws ec2 describe-security-groups --filters "Name=group-name,Values=$NAME" "Name=vpc-id,Values=$VPC" --query 'SecurityGroups[0].GroupId' --output text)
if [ "$SG" = "None" ]; then
  SG=$(aws ec2 create-security-group --group-name "$NAME" --description "AgentX PS1 web and SSH" --vpc-id "$VPC" --query GroupId --output text)
  MYIP=$(curl -s https://checkip.amazonaws.com)
  aws ec2 authorize-security-group-ingress --group-id "$SG" --ip-permissions \
    "IpProtocol=tcp,FromPort=80,ToPort=80,IpRanges=[{CidrIp=0.0.0.0/0}],Ipv6Ranges=[{CidrIpv6=::/0}]" \
    "IpProtocol=tcp,FromPort=443,ToPort=443,IpRanges=[{CidrIp=0.0.0.0/0}],Ipv6Ranges=[{CidrIpv6=::/0}]" \
    "IpProtocol=tcp,FromPort=22,ToPort=22,IpRanges=[{CidrIp=$MYIP/32,Description=deployer}]" >/dev/null
fi

AMI=$(aws ssm get-parameter --name /aws/service/canonical/ubuntu/server/24.04/stable/current/arm64/hvm/ebs-gp3/ami-id \
  --query Parameter.Value --output text)
USER_DATA=$(mktemp)
sed -e "s#__REPO__#$REPO#" -e "s#__BRANCH__#$BRANCH#" -e "s#__DOMAIN__#$DOMAIN#" user-data.sh > "$USER_DATA"

ID=$(aws ec2 run-instances --image-id "$AMI" --instance-type "$INSTANCE_TYPE" --key-name "$NAME" \
  --security-group-ids "$SG" --user-data "file://$USER_DATA" \
  --metadata-options HttpTokens=required,HttpEndpoint=enabled \
  --block-device-mappings 'DeviceName=/dev/sda1,Ebs={VolumeSize=12,VolumeType=gp3,Encrypted=true,DeleteOnTermination=true}' \
  --tag-specifications "ResourceType=instance,Tags=[{Key=Name,Value=$NAME},{Key=project,Value=agentx-ps1}]" \
  --query 'Instances[0].InstanceId' --output text)
rm -f "$USER_DATA"
echo "launched $ID, waiting for it to run..."
aws ec2 wait instance-running --instance-ids "$ID"
# A fixed address (Elastic IP) that the domain points at: reuse the project's, or make one.
ALLOC=$(aws ec2 describe-addresses --filters "Name=tag:Name,Values=$NAME" --query 'Addresses[0].AllocationId' --output text)
if [ "$ALLOC" = "None" ]; then
  ALLOC=$(aws ec2 allocate-address --domain vpc --tag-specifications "ResourceType=elastic-ip,Tags=[{Key=Name,Value=$NAME}]" --query AllocationId --output text)
fi
aws ec2 associate-address --instance-id "$ID" --allocation-id "$ALLOC" --allow-reassociation >/dev/null
IP=$(aws ec2 describe-addresses --allocation-ids "$ALLOC" --query 'Addresses[0].PublicIp' --output text)
URL="https://${IP//./-}.sslip.io"
[ -n "$DOMAIN" ] && URL="https://$DOMAIN"
echo "instance $ID at $IP"

echo "waiting for the app (setup takes 2 to 4 minutes)..."
for _ in $(seq 1 90); do
  if curl -sf --max-time 5 "$URL/api/health" >/dev/null; then
    echo "READY  $URL"
    echo "SSH    ssh -i $KEY_FILE ubuntu@$IP"
    exit 0
  fi
  sleep 5
done
echo "not answering yet at $URL; see the log: ssh -i $KEY_FILE ubuntu@$IP sudo tail -50 /var/log/agentx-setup.log"
exit 1
