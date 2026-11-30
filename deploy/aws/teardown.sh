#!/bin/bash
# Remove everything deploy.sh created: the instance (and its disk), the firewall group and the key pair.
# Usage: deploy/aws/teardown.sh
set -euo pipefail
REGION="${REGION:-ap-southeast-2}"
NAME="${NAME:-agentx-ps1}"
aws() { command aws --region "$REGION" "$@"; }

IDS=$(aws ec2 describe-instances --filters "Name=tag:Name,Values=$NAME" "Name=instance-state-name,Values=pending,running,stopping,stopped" \
  --query 'Reservations[].Instances[].InstanceId' --output text)
if [ -n "$IDS" ]; then
  echo "terminating $IDS"
  aws ec2 terminate-instances --instance-ids $IDS >/dev/null
  aws ec2 wait instance-terminated --instance-ids $IDS
fi
ALLOC=$(aws ec2 describe-addresses --filters "Name=tag:Name,Values=$NAME" --query 'Addresses[0].AllocationId' --output text)
[ "$ALLOC" != "None" ] && aws ec2 release-address --allocation-id "$ALLOC" && echo "released Elastic IP $ALLOC"
SG=$(aws ec2 describe-security-groups --filters "Name=group-name,Values=$NAME" --query 'SecurityGroups[0].GroupId' --output text)
[ "$SG" != "None" ] && aws ec2 delete-security-group --group-id "$SG" && echo "deleted security group $SG"
aws ec2 delete-key-pair --key-name "$NAME" >/dev/null 2>&1 && echo "deleted key pair $NAME"
rm -f "$HOME/.ssh/$NAME.pem"
echo "done"
