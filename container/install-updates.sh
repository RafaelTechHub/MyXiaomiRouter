#!/bin/sh
set -eu
cd "$(dirname "$0")"
test "$(id -u)" = 0 || { echo 'Run with sudo'; exit 1; }
name=${1:-myxiaomi}
case "$name" in -*|*[!A-Za-z0-9_.-]*) echo 'Supply the Docker container name'; exit 1;; esac
project=$(docker inspect --type container --format '{{if .Config.Labels}}{{index .Config.Labels "com.docker.compose.project"}}{{end}}' "$name")
addr=$(docker inspect --type container --format '{{range .Config.Env}}{{println .}}{{end}}' "$name" | sed -n 's/^LAN_ADDRESS=//p')
case "$addr" in ''|*[!0-9.]*) echo 'Missing LAN_ADDRESS'; exit 1;; esac
args=''
if test -n "$project"; then
    case "$project" in -*|*[!a-z0-9_-]*) echo 'Invalid project name'; exit 1;; esac
    docker compose version
    args="--project $project"
fi
dest=/etc/myxiaomi-update
install -d -m 700 "$dest"
install -m 600 update.py ../compose.yaml "$dest/"
umask 077
printf 'CONTAINER=%s\nPROJECT_ARGS=%s\nLAN_ADDRESS=%s\n' "$name" "$args" "$addr" > "$dest/target"
install -m 644 myxiaomi-update.service myxiaomi-update.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now myxiaomi-update.timer
systemctl list-timers myxiaomi-update.timer --no-pager
