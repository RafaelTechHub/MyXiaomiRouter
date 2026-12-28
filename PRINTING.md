# Printing on your network

**SNMP printer monitoring** · Sign in or refresh, then open Connected devices (Devices on Android). A toner or supply gauge turns amber at 20% or below. Open **Status history** for the latest 30 readings per printer, stored locally on the app host. Alerts appear in the app on refresh.

The app sends only fixed SNMPv1 GET requests to UDP 161 on up to eight private IPv4 addresses advertising print services on the router-facing LAN. It uses the standard public read community. SNMPv1 is unencrypted. Use a trusted network. No SNMP configuration writes, automatic test pages, push notifications or continuous polling are involved.

The monitor reads the first printer, first supply and first tray. Devices may expose additional cartridges or trays that are not shown. A negative tray reading means the exact count is unavailable. Capacity is not a paper count. Alerts depend on what the printer reports, including jam, paper, toner, door and maintenance flags. A sleeping or disconnected device may stop advertising. Missing devices are tracked for the current session. IPP can fail while SNMP still responds.

History is grouped by router, printer IP and advertised name. A changed address or name starts a new history. Times use UTC. Windows and Pi use printer-history.json alongside the router profiles, with a limit of 128 printer identities. For a LAN dashboard the data lives on the server and is visible to signed-in users of that router. Android stores readings in app-private preferences. No print documents are stored.

**Automatic printer discovery** runs on sign-in and router refresh. Open the network map in Overview or Devices (Android) to select a printer. The dashboard discovers on its host network. Docker needs host networking. A printer must answer IPv4 mDNS on the router-facing LAN. The app combines IPP, IPPS, LPD and raw printer announcements by responding address. A saved nickname stays visible. Advertising a service does not guarantee IPP support. For sleeping printers, wake them and refresh. If multicast is blocked, enter the IP manually.

## Use an existing printer

On Windows or the LAN dashboard, open **Overview → Printers · IPP**. On Android open **Devices → Find printers**. Enter the Raspberry Pi or printer's private IPv4 address. The router address is prefilled so you can check whether it offers compatible print queues. A negative result does not rule out other protocols.

Alternatively, select a **network map** node and use **Find printers** or **Printers and queue**. Choose the Pi for USB printers. A USB printer has no separate LAN address. Printer icons are name hints. Only a successful IPP response confirms support.

The app checks that address on TCP 631 for CUPS queues, then tries a direct printer at /ipp/print. Select the queue to check status, inspect active jobs or send a one-page test. The app checks the queue first and prefers PDF. It falls back to plain text only when advertised and PDF is absent. If formats are omitted it tries PDF once. A stopped queue or a blocking fault prevents submission.

On sign-in and refresh, the map checks up to eight discovered IPP hosts and lists reported faults, including paper jams, missing paper, open covers and low toner. A previously discovered printer that disappears is flagged for this session. Missing advertisements or timeouts may mean sleep, blocked multicast or a network interruption. They cannot identify a paper fault. IPPS-only or raw-only services may lack status. Select the queue to check again. After a test submission the app checks once more after three seconds. It does not automatically retry or continuously poll. Acceptance means the job reached the queue. Check the paper or queue before retrying.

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
