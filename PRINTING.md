# Printing on your network

**Background printer alerts** · Windows desktop checks while signed in, including when minimized. The Windows LAN launcher, Pi and Docker dashboard check while running. Every five minutes the host checks for low toner or supply (20% or less), paper shortages, jams and offline printers. The APK uses manual checks only.

Open the LAN dashboard and choose **Enable browser notifications** to receive desktop browser alerts. Allow notifications for this HTTPS site. The dashboard shows alerts even if browser notifications are blocked. Keep a signed-in tab open. The host continues sampling when the tab closes, but browser delivery stops when the session expires.

**Android** · Open Devices → Printers → Refresh printers. Discovery, toner checks and controls are user-initiated. No printer tasks run in the background.

The host monitors the first eight discovered addresses. The LAN service begins with its first configured router or the default address and adds routers as their dashboards open. It uses mDNS and read-only SNMP checks without router passwords. Two consecutive missed discovery and status checks trigger an offline warning. Sleep, network interruption or unsupported protocols can cause false warnings. A warning is sent once per condition until recovery during a monitoring session. Restarting the host can notify again. Windows shows temporary popups. Browser updates use 30-second polling without extending the 15-minute idle session. Delivery may be delayed in suspended tabs. No external push service is used.

The app sends only fixed SNMPv1 GET requests to UDP 161 on up to eight private IPv4 addresses advertising print services on the router-facing LAN. It uses the standard public read community. SNMPv1 is unencrypted. Use a trusted network. No SNMP configuration writes, automatic test pages, push notifications or continuous polling are involved.

The monitor reads the first printer, first supply and first tray. Devices may expose additional cartridges or trays that are not shown. A negative tray reading means the exact count is unavailable. Capacity is not a paper count. Alerts depend on what the printer reports, including jam, paper, toner, door and maintenance flags. A sleeping or disconnected device may stop advertising. Missing devices are tracked for the current session. IPP can fail while SNMP still responds.

History is grouped by router, printer IP and advertised name. A changed address or name starts a new history. Times use UTC. Windows and Pi use printer-history.json alongside the router profiles, with a limit of 128 printer identities. For a LAN dashboard the data lives on the server and is visible to signed-in users of that router. Android stores readings in app-private preferences. No print documents are stored.

**Automatic printer discovery** on Windows and the LAN dashboard also runs on sign-in and router refresh. Open the network map in Overview to select a printer. The dashboard discovers on its host network. Docker needs host networking. A printer must answer IPv4 mDNS on the router-facing LAN. The app combines IPP, IPPS, LPD and raw printer announcements by responding address. A saved nickname stays visible. Advertising a service does not guarantee IPP support. For sleeping printers, wake them and refresh. If multicast is blocked, enter the IP manually.

## Use an existing printer

On Windows or the LAN dashboard, open **Overview → Printers · IPP**. On Android open **Devices → Printers → Enter printer IP**. Enter the Raspberry Pi or printer's private IPv4 address. The router address is prefilled so you can check whether it offers compatible print queues. A negative result does not rule out other protocols.

On Windows or the dashboard, you can also select a **network map** node and use **Find printers** or **Printers and queue**. Choose the Pi for USB printers. A USB printer has no separate LAN address. Printer icons are name hints. Only a successful IPP response confirms support.

The app checks that address on TCP 631 for CUPS queues, then tries a direct printer at /ipp/print. Select the queue to check status, inspect active jobs or send a one-page test. The app checks the queue first and prefers PDF. It falls back to plain text only when advertised and PDF is absent. If formats are omitted it tries PDF once. A stopped queue or a blocking fault prevents submission.

On Windows and the LAN dashboard, the map checks up to eight discovered IPP hosts and lists reported faults, including paper jams, missing paper, open covers and low toner. A previously discovered printer that disappears is flagged for this session. Missing advertisements or timeouts may mean sleep, blocked multicast or a network interruption. They cannot identify a paper fault. IPPS-only or raw-only services may lack status. Select the queue to check again. After a test submission Windows and the LAN dashboard check once more after three seconds. On Android request a queue update manually. The app never retries a print automatically. Acceptance means the job reached the queue. Check the paper or queue before retrying.

For documents, use your operating system's print dialog. On Windows open Settings → Bluetooth & devices → Printers & scanners → Add device. On Android enable a compatible print service in Print settings and select Print in the document app. If automatic detection fails, use the Pi address or the queue URI where supported. Documents do not pass through MyXiaomiRouter.

## Optional Raspberry Pi print server

Use Raspberry Pi OS on a trusted LAN. The dashboard does not need administrator rights. CUPS runs directly on the Pi, including when the dashboard runs in Docker. No USB passthrough is needed. The setup file is included in both Pi archives. From the extracted folder on the Pi run

```sh
sudo python3 -I setup-print.py
```

1. Approve installation of CUPS, drivers and Avahi. Installation needs internet access. Choose a new queue name such as Office.
2. For USB, connect and power on the printer. Choose its USB entry, search by model, and choose the matching driver. Some models need a separate manufacturer driver. For a network printer use its IPP Everywhere URI, for example `ipp://192.168.31.40/ipp/print`.
3. Review sharing before confirming. This enables CUPS sharing on directly connected networks, including other queues already marked shared. Avoid untrusted networks. Never forward port 631 to the internet. The app uses unencrypted IPP and does not send router credentials.
4. Select the Pi on the map and test. For a Pi at 192.168.31.50 use `ipp://192.168.31.50:631/printers/Office`. Run the setup again to add a different printer.

Check or stop sharing on the Pi with

```sh
lpstat -t
sudo lpadmin -p Office -o printer-is-shared=false
# Disable all CUPS sharing if appropriate
sudo cupsctl --no-share-printers
```

See the [CUPS sharing guide](https://www.cups.org/doc/sharing.html) for network policy and [lpadmin](https://www.cups.org/doc/man-lpadmin.html) for queue administration.
