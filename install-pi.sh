#!/bin/sh
set -eu
cd "$(dirname "$0")"
test "$(id -u)" = 0 || { echo 'Run with sudo'; exit 1; }
address=$(python3 -c 'import ipaddress,sys
a=ipaddress.IPv4Address(sys.argv[1])
if not any(a in ipaddress.ip_network(n) for n in ("192.168.0.0/16","10.0.0.0/8","172.16.0.0/12")): sys.exit("Use a private IPv4 address")
print(a)' "$1")
apt-get update
apt-get install -y python3-venv python3-tk iproute2 iputils-ping curl ca-certificates
ip -4 -o addr show | grep -Fq " $address/" || { echo 'Choose an IP assigned to the Pi'; exit 1; }
id myxiaomi >/dev/null 2>&1 || useradd --system --home-dir /var/lib/myxiaomi --shell /usr/sbin/nologin myxiaomi
install -d /opt/myxiaomi/templates
install -m644 *.py requirements.txt /opt/myxiaomi/
install -m644 templates/*.html /opt/myxiaomi/templates/
python3 -m venv /opt/myxiaomi/venv
/opt/myxiaomi/venv/bin/python -m pip install -r requirements.txt
/opt/myxiaomi/venv/bin/python /opt/myxiaomi/lan.py --self-test
printf 'LAN_ADDRESS=%s\n' "$address" >/etc/myxiaomi.conf
install -m644 myxiaomi.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable myxiaomi
systemctl restart myxiaomi
echo "Run sudo /opt/myxiaomi/venv/bin/python /opt/myxiaomi/pi_server.py pair"
