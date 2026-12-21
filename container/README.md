# MyXiaomiRouter on a 64-bit Raspberry Pi

Choose **Docker Compose** or **Podman Quadlet**. Run only one dashboard per address. If the native Pi service is already running, stop it before switching. Use a reserved LAN IPv4 address and keep TCP 8443 on the trusted LAN. Host networking lets the dashboard check the Pi's route to the router. Do not forward the port to the internet.

## Docker Compose

For a direct installation from GitHub Container Registry, see the [public image commands](https://github.com/RafaelTechHub/MyXiaomiRouter#pull-from-github-container-registry). The steps below use the offline bundle.

Copy the bundle to the Pi and extract it. In that directory, with Docker Engine and Compose installed, replace the example address with the **Pi's** address from `hostname -I`.

```sh
sha256sum -c MyXiaomiRouter-linux-arm64.tar.gz.sha256
sudo systemctl enable --now docker
sudo docker load -i MyXiaomiRouter-linux-arm64.tar.gz
printf 'LAN_ADDRESS=192.168.31.50\n' > .env
sudo docker compose up -d
sudo docker compose ps
sudo docker compose exec myxiaomi python pi_server.py pair
```

The default QR opens the pairing page. Compare the browser's certificate fingerprint with the terminal before entering anything. If you cannot verify the fingerprint, stop. Each service restart rotates the certificate and pairing code.

For **one-time administrator login**, use a private interactive terminal. Enter the router password at the prompt, then scan the new QR with your phone on the same LAN. The first scan grants administrator access. The link expires after 90 seconds or one use. Keep it out of screenshots and terminal recordings.

```sh
sudo docker compose exec myxiaomi python pi_server.py login
```

The default router profile uses HTTP to 192.168.31.1. Browser access uses HTTPS. Profiles persist in the named volume under MyXiaomiRouter/routers.json. Dashboard sessions do not survive a restart. Docker starts the container when the daemon starts unless you stopped it manually. Run `sudo docker compose down` to remove the container while preserving profiles.

## Podman with systemd

Use a recent Podman with Quadlet. From the extracted directory, replace the example IP in myxiaomi.container with the Pi's LAN address. The commands use rootful Podman. The application runs as UID 10001.

```sh
sha256sum -c MyXiaomiRouter-linux-arm64.tar.gz.sha256
sudo podman load -i MyXiaomiRouter-linux-arm64.tar.gz
sudo install -d /etc/containers/systemd
sudo install -m 644 myxiaomi.container /etc/containers/systemd/myxiaomi.container
sudo systemctl daemon-reload
sudo systemctl start myxiaomi.service
sudo systemctl status myxiaomi.service --no-pager
sudo podman exec -it myxiaomi python pi_server.py pair
sudo podman exec -it myxiaomi python pi_server.py login
```

Quadlet uses multi-user.target for boot startup. The generated service restarts on process exit. To stop it for the current boot use `sudo systemctl stop myxiaomi.service`. To disable future startup, move the Quadlet file out of /etc/containers/systemd and reload systemd. Do not install this Quadlet alongside the native service with the same name.

## Build from the repository

On an ARM64 Pi, run either command from the repository root. Building requires internet access. Loading the supplied image does not.

```sh
docker build -t localhost/myxiaomirouter:arm64 .
podman build --format docker -t localhost/myxiaomirouter:arm64 .
```

The health check verifies the live certificate against the service's local fingerprint and requests the pairing page. It does not sign in to the router or change settings. An unhealthy status alone does not trigger a restart.

The ARM64 archive was cross-built on x86-64 with ARM64 Debian libraries and Python wheels. QEMU ran the server and interactive QR login against a simulated router. Chromium opened the dashboard and rejected replay. Podman restarted the native x86-64 container after its process exited. A temporary systemd target started a test instance using the Quadlet configuration. A physical Pi reboot and Docker Engine startup remain untested.
