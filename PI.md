## Raspberry Pi OS (64-bit)

For a custom local MiWiFi account, add `--username NAME` to the `pi_server.py login` command. The default username is `admin`. Keep passwords at the interactive prompt.

[Printer setup and queue management](PRINTING.md) · Select a device in the map to check IPP printers and send a test page. USB and network print server setup runs only on Raspberry Pi OS.

Use a Pi on a trusted LAN with a reserved private IPv4 address. The Pi serves the dashboard without a Windows PC or graphical session. Installation needs internet access for packages. Extract the Pi archive into a new directory and replace the example address with the Pi's address.

~~~sh
mkdir myxiaomi-pi
tar -xzf MyXiaomiRouter-Pi.tar.gz -C myxiaomi-pi
cd myxiaomi-pi
hostname -I
sudo sh install-pi.sh 192.168.31.50
sudo systemctl status myxiaomi --no-pager
sudo /opt/myxiaomi/venv/bin/python /opt/myxiaomi/pi_server.py pair
~~~

For direct admin sign-in, run the following from a private terminal. Enter the router password at the prompt. The default profile uses HTTP to 192.168.31.1. The phone connects to the Pi using HTTPS.

~~~sh
sudo /opt/myxiaomi/venv/bin/python /opt/myxiaomi/pi_server.py login
~~~

Verify the browser's certificate SHA-256 against the host before proceeding. Keep login QR codes private, including terminal scrollback. The first scan grants admin access for a session with a 15-minute idle timeout. Each login QR expires after 90 seconds or one use. A new login QR replaces the previous unused one.

The service starts on boot and listens on the chosen IP on TCP 8443. Keep this port LAN-only. To change the address edit /etc/myxiaomi.conf and run `sudo systemctl restart myxiaomi`. Stop automatic sharing with `sudo systemctl disable --now myxiaomi`. Each restart changes the certificate and pairing code. Router profiles use /var/lib/myxiaomi/MyXiaomiRouter/routers.json with the Windows profile format. Linux route checks require iproute2. Adaptive measurements need permission for the service user to run ping. Pi support has been tested with Linux containers and a simulated router. Physical ARM hardware and boot startup remain unverified.

### Dashboard controls and profiles

Run the installed command as the service account so the dashboard can read profiles and certificate pins. For Docker, replace `mxr` with `docker exec -it myxiaomirouter python pi_server.py`, substituting your container name if necessary.

~~~sh
mxr() { sudo -u myxiaomi /opt/myxiaomi/venv/bin/python /opt/myxiaomi/pi_server.py "$@"; }
mxr addresses
mxr status
mxr profiles
~~~

`addresses` lists candidate local IPv4 addresses. `status` verifies the dashboard certificate and pairing page from the host, checks for the route and ping programs, and reports whether an unused login QR is pending. This does not test connectivity from a phone or the service account's permission to send pings. Run `mxr cancel-login` to cancel an unused admin login QR immediately. Existing browser sessions and the ordinary pairing code remain active.

Use `mxr save-profile --router 192.168.31.1 --name Home` to save an HTTP profile, or supply `--https-fingerprint` with the independently verified router SHA-256 fingerprint for HTTPS. Use `mxr remove-profile` with the same address and name to remove it. Profiles previously written under the root user's home directory must be recreated under the service account. Scheduled image updates are specific to Docker.

## WAN assessment

Use All settings & tests → Internet → WAN performance assessment. The Pi must route directly through the Xiaomi gateway. Run a local check as the service user with `ping -4 -c 1 127.0.0.1`. For unprivileged ICMP, the service's group must be allowed by `/proc/sys/net/ipv4/ping_group_range`. Host-network containers inherit the host range. The app does not change kernel settings or request privileged mode. Use a wired host when possible. Comparing both WANs in failover temporarily switches the whole household and uses up to about 1.12 GB of test payload.
