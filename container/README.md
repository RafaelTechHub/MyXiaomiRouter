# MyXiaomiRouter on a 64-bit Raspberry Pi

[Printer setup and queue management](https://github.com/RafaelTechHub/MyXiaomiRouter/blob/main/PRINTING.md) · Select a device in the map to check IPP printers and send a test page. USB and network print server setup runs only on Raspberry Pi OS.

Choose **Docker Compose** or **Podman Quadlet**. Run only one dashboard per address. If the native Pi service is already running, stop it before switching. Use a reserved LAN IPv4 address and keep TCP 8443 on the trusted LAN. Host networking lets the dashboard check the Pi's route to the router. Do not forward the port to the internet.

## Raspberry Pi automatic image updates

On 64-bit Raspberry Pi OS with Docker Engine and Python 3 installed, use the Docker bundle. For a **new installation**, run these commands on the Pi from the download directory. Substitute the Pi's reserved LAN IPv4 address for the example. Use a trusted LAN and keep TCP 8443 off the public internet.

```sh
mkdir myxiaomi
tar -xf MyXiaomiRouter-Pi-Docker-bundle.tar -C myxiaomi
cd myxiaomi
hostname -I
sudo sh setup-pi.sh 192.168.31.50
sudo docker exec -it myxiaomi python pi_server.py pair
```

The installer checks the image against the bundled checksum, starts Docker at boot, starts the dashboard and enables the update timer after HTTPS is healthy. Verify the certificate fingerprint before pairing. For single-use QR administrator login, run `sudo docker exec -it myxiaomi python pi_server.py login` in a private terminal.

**Already using Docker?** Extract the current bundle in a new directory. Keep your existing container and volume. Run only the update installer below with the container name from `sudo docker ps`. For Compose, set `MYXIAOMI_IMAGE=ghcr.io/rafaeltechhub/myxiaomirouter:latest` in your original project’s .env and use the current compose.yaml there too, so manual restarts use the same image. The installer supports the standard host-network Docker and Compose layouts, one installation per Pi. Customized deployments, Podman Quadlet and native systemd installations need their own update process.

```sh
sudo docker ps --format '{{.Names}}'
sudo sh container/install-updates.sh myxiaomi
```

### How updates work

- The host checks the public ARM64 `latest` tag every night between 04:00 and 04:15 local time. It skips stopped containers and unchanged images. New stable GitHub releases publish the verified ARM64 archive to GHCR. A registry outage leaves the running version in place.
- From v1.0.6, the dashboard defers updates while a browser session, pairing request or login QR is active. Sign out when finished. The first upgrade from v1.0.5 lacks this check. Stop any active tests and restore the adaptive balancing baseline before that upgrade.
- Router settings stay on the router. The host keeps the same LAN address and named volume for profiles and certificate pins. It copies the volume contents into a private directory under `/var/lib/myxiaomi-update/` before replacement. If the HTTPS check fails, it attempts to restart the previous image on the same volume. Backups are kept for manual recovery. Review their disk usage periodically. Never use `docker compose down -v` to update.
- Restarting briefly disconnects the dashboard and rotates the browser certificate and pairing code. Verify the new fingerprint and pair again. In-memory sessions and ongoing browser tasks do not transfer.

```sh
sudo systemctl list-timers myxiaomi-update.timer
sudo journalctl -u myxiaomi-update.service -n 40 --no-pager
# Run a check and apply any eligible update now
sudo systemctl start myxiaomi-update.service
# Optional: disable scheduled updates without stopping the dashboard
sudo systemctl disable --now myxiaomi-update.timer
```

### Router profiles on the Pi

The Windows LAN launcher and Pi use the same browser screens. Menus depend on router capabilities. Host credentials and profiles are separate. The Pi does not access Windows Credential Manager. For the native Pi service use `sudo /opt/myxiaomi/venv/bin/python /opt/myxiaomi/pi_server.py` in place of the Docker command prefix.

```sh
sudo docker exec myxiaomi python pi_server.py profiles
sudo docker exec myxiaomi python pi_server.py save-profile --router 192.168.31.1 --name Home
sudo docker exec -it myxiaomi python pi_server.py login --router 192.168.31.1
```

New profiles use HTTP unless you provide `--https-fingerprint` with an independently verified router certificate SHA-256 fingerprint. To remove a profile, use `remove-profile` with the matching address and name. Removing a profile retains its certificate pin. The default router address stays available.

## Docker Compose without scheduled updates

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
