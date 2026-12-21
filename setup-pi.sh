#!/bin/sh
set -eu
cd "$(dirname "$0")"
test "$(id -u)" = 0 || { echo 'Run with sudo'; exit 1; }
test "$(uname -m)" = aarch64 || { echo 'Use 64-bit Raspberry Pi OS'; exit 1; }
addr=${1:?Supply the Pi LAN IPv4 address}
python3 - "$addr" <<'PY'
import ipaddress,sys
a=ipaddress.IPv4Address(sys.argv[1])
if not any(a in ipaddress.ip_network(n) for n in ("192.168.0.0/16","10.0.0.0/8","172.16.0.0/12")):
    sys.exit("Expected a private LAN address")
PY
ip -4 -o addr show | grep -Fq " $addr/" || { echo 'Address not assigned to this Pi'; exit 1; }
command -v docker >/dev/null
systemctl enable --now docker
if docker container inspect myxiaomi >/dev/null 2>&1; then
    echo 'Container already exists. Use container/install-updates.sh for existing installs.'
    exit 1
fi
if test -f MyXiaomiRouter-linux-arm64.tar.gz; then
    sha256sum -c MyXiaomiRouter-linux-arm64.tar.gz.sha256
    docker load -i MyXiaomiRouter-linux-arm64.tar.gz
    image=localhost/myxiaomirouter:arm64
else
    image=ghcr.io/rafaeltechhub/myxiaomirouter:latest
    docker pull "$image"
fi
docker run -d --name myxiaomi --network host --restart unless-stopped \
    --stop-timeout 90 --cap-drop ALL --security-opt no-new-privileges:true \
    -e "LAN_ADDRESS=$addr" -v myxiaomi-data:/var/lib/myxiaomi \
    --tmpfs /run/myxiaomi:mode=0700,uid=10001,gid=10001 "$image"
for attempt in $(seq 1 30); do
    if docker exec myxiaomi python pi_server.py health >/dev/null 2>&1; then
        sh container/install-updates.sh myxiaomi
        echo "Ready at https://$addr:8443"
        echo "Run sudo docker exec -it myxiaomi python pi_server.py pair"
        exit 0
    fi
    sleep 2
done
echo 'Dashboard did not start. Check sudo docker logs myxiaomi. Timer not enabled.'
exit 1
