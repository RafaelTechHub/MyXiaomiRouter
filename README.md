# MyXiaomiRouter for Windows 11, Raspberry Pi OS and Android

Manage compatible Xiaomi and Redmi routers in English over your local network. Explore connected devices, check both internet links and review changes before applying them.

**[Download the latest release](https://github.com/RafaelTechHub/MyXiaomiRouter/releases/latest)** · [Setup](#connecting-to-your-router) · [Performance tests](#wan-performance-assessment) · [Support the project](#support-the-project)

## Screenshots

These examples use simulated networks, devices and traffic. Available controls depend on the router and firmware. Select an image to see it at full size.

[Windows](#windows-desktop) · [Android](#android-app) · [LAN and Raspberry Pi](#lan-and-raspberry-pi) · [Printers](#printer-gallery) · [Diagnostics](#diagnostics-gallery) · [QR pairing](#qr-pairing)

### Windows desktop

Filter the network map by Ethernet, 2.4 GHz or 5 GHz. Select a device to inspect its connection.

![Windows network map with ten devices grouped by connection type](docs/screenshots/windows-map.png)

| Router sign-in | Wireless settings |
|:---:|:---:|
| ![Dark sign-in screen with a sample router profile](docs/screenshots/sign-in.png) | ![Windows controls for unified bands and Wi-Fi security](docs/screenshots/windows-wireless.png) |

### Android app

| Home | Wireless settings | Device access |
|:---:|:---:|:---:|
| ![Android home screen with traffic and navigation tabs](docs/screenshots/android-home.png) | ![Wi-Fi network name, masked password and security controls](docs/screenshots/android-wireless.png) | ![Tablet access menu with separate internet and Wi-Fi restrictions](docs/screenshots/android-access.png) |

### LAN and Raspberry Pi

The browser dashboard shows live traffic and which internet connection is active. The Raspberry Pi package and Docker image use this same interface.

![Dark LAN dashboard with WAN1 preferred and WAN2 on standby](docs/screenshots/lan-dashboard.png)

On Raspberry Pi, check how much memory the dashboard uses and how much storage is free on the host.

![Raspberry Pi dashboard showing sample RAM, app files, profiles and free storage](docs/screenshots/pi-resources.png)

### Printer gallery

These screenshots use simulated printers, supply readings and print queues. Open **Overview → Connected devices** to locate a printer on the network map.

![Printer dashboard showing Office LaserJet and Studio Laser alongside a Raspberry Pi on the network map](docs/screenshots/printer-dashboard.png)

#### SNMP toner levels and printer alerts

The Office LaserJet is idle with 18% toner left. The Studio Laser has 76% toner but has stopped because its paper tray is empty. Open **Status history** to see how readings changed. Available readings depend on the printer’s SNMP support.

| Toner levels and status history | Dashboard alerts |
|:---:|:---:|
| ![SNMP toner bars at 18% and 76% with paper levels and two timestamped readings](docs/screenshots/snmp-toner.png) | ![Low toner and out-of-paper warnings with the option to enable browser notifications](docs/screenshots/printer-alerts.png) |

#### Raspberry Pi print server

After [setting up printer sharing on the Pi](PRINTING.md), enter the Pi’s address under **Printers · IPP** and choose **Find printers**. Select **View queue** to check pending jobs without printing a test page. The simulated Office queue below is idle.

![Raspberry Pi shared Office queue showing its IPP address and no pending jobs](docs/screenshots/pi-print-server.png)

### Diagnostics gallery

These LAN and Raspberry Pi screens use **simulated results**. The DNS rankings and speeds are examples. Run the tests on your own network before changing settings.

| DNS benchmark | Speed test |
|:---:|:---:|
| ![DNS benchmark ranking three resolvers by successful responses and median time](docs/screenshots/dns.png) | ![Speed test showing 682.40 Mbps download and 218.60 Mbps upload on the current route](docs/screenshots/speed.png) |
| Check how often each resolver answers, then compare typical and slow responses. | Measure the dashboard host’s current route. Use the WAN comparison below to isolate each link. |

#### Adaptive load balancing

The 700/500 Mbps baseline assigns 58.3% of new traffic to WAN1 and 41.7% to WAN2. The monitor flags WAN2 as weaker in this sample. The percentages describe routing weights, not measured speeds.

![Automatic balancing with a 15-minute interval and a 3% loss threshold](docs/screenshots/adaptive.png)

#### WAN performance graphs

The [WAN performance assessment](#wan-performance-assessment) measures each link separately. In this example, WAN2 reaches 472.1 Mbps downstream but slows interactive traffic during uploads.

![Download and upload throughput for WAN1 and WAN2 over four IPv4 transfers](docs/screenshots/throughput.png)

| WAN1 | WAN2 |
|:---:|:---:|
| ![WAN1 latency to Cloudflare rises from 7 ms idle to 25 ms during upload](docs/screenshots/wan1-delay.png) | ![WAN2 latency to Cloudflare rises from 17 ms idle to 88 ms during upload](docs/screenshots/wan2-delay.png) |
| ![WAN1 jitter and zero missed replies across all three phases](docs/screenshots/wan1-quality.png) | ![WAN2 upload jitter reaches 12.4 ms and 8.3% of probes go unanswered](docs/screenshots/wan2-quality.png) |

Each graph has its own scale. Compare the numbers across links. During upload, Cloudflare latency increases by **18 ms on WAN1** and **71 ms on WAN2**. WAN2 also misses one of twelve replies from each target.

### QR pairing

Open **Name sync → Create sync code** on the dashboard. In Android, choose **Router → Name sync → Scan QR code**. [See the pairing instructions](#sync-wan-and-device-names) for details.

**The example QR below contains only demo text.** Use your own dashboard to pair and keep its code private.

<details>
<summary>Preview the name sync screen</summary>

<img src="docs/screenshots/lan-name-sync.png" width="400" alt="Dashboard showing a demonstration QR and manual pairing option">

</details>

## Features and compatibility


**Device access from the map** · On the validated RN02 firmware, select a connected client on the diagram. On Android, tap **Device access**. **Block internet** applies the router’s MAC-based WAN permission and leaves LAN access available. Select **Allow internet** to reverse it. **Block Wi-Fi** appears for wireless clients when the router’s Wi-Fi blocklist is already active. This may disconnect the device immediately. Remove its MAC under **Access control** or **Router → Wi-Fi filter** on Android. The map never enables filtering or switches list modes. Protected clients, access points and the management device are excluded. Randomized MAC addresses can change which rules apply. These controls do not filter individual ports or websites.


**Visual controls · v1.1.3** — The LAN and Pi dashboards use icon shortcuts and relative download and upload bars. The longer bar indicates the higher current rate. Open Traffic for history. Android keeps four labeled tabs and uses icons for theme, refresh and screen controls. Long-press a toolbar action for its label. The icons are bundled for offline use.


**Xiaomi and Redmi sign-in** · Enter the router's LAN address and its local administrator password. Leave the username as **admin** for a password-only MiWiFi page. Change it only if your device uses another local account. The app recognizes SHA-256 and older SHA-1 MiWiFi challenges with supported page metadata. Unknown methods stop before credentials are submitted. ISP-specific portals, cloud-only login and other authentication protocols may be incompatible. Other firmware uses per-setting checks. AX3000 and Redmi hardware require live verification.

**Detected settings** · On other compatible firmware, open Overview in Windows or the LAN/Pi settings dashboard, or Router details on Android. The app checks the authenticated web interface for a known save action and reads the current value. It can offer router name, status LED, target wake time, automatic channel adjustment, multi-link operation, Xiaomi IoT relay and UPnP. Discovery sends no changes. Review one change at a time. The app rechecks the firmware and previous value before saving and reads back the result. A listed action can still be rejected by firmware. If verification fails, refresh before retrying. Refresh to detect changes after a firmware update.

**Compatible network settings in v1.1.3** · On Windows, LAN and Pi, look under Wireless, Internet and DHCP. On Android, open Router → Advanced settings. The app matches local management actions to supported response formats, independently for each page.

| Area | When detected |
|---|---|
| Two Wi-Fi radios | Edit names, keys, security, visibility and transmit power. Keep existing band steering and channels. |
| Primary WAN | Configure DHCP DNS, PPPoE credentials and MTU, or static IPv4 and gateway. Modes depend on the router page and current settings. Use HTTPS to protect ISP credentials. |
| Active dual WAN | Change load balancing capacities or prefer either WAN with failover. Keep existing port assignments. Both uplinks must be readable and target links must pass router diagnostics. Set up the ports in Xiaomi’s interface on unverified firmware. |
| Active /24 or /16 DHCP server | Change the pool, lease time, DNS and gateway. Disabling DHCP is unavailable on unverified firmware. |
| Firmware | See detected update checks, status when available and upload support. Online checks require approval. For other models, stage the official update in Xiaomi’s interface and refresh. Installation approval appears only when the router exposes the permission action and reports a staged, newer release matching its hardware. Local image flashing still requires a validated profile. Reconnect after reboot and verify the installed version. |

AX3000 compatibility was tested using simulated responses. Regional revisions, ISP firmware and Redmi models may expose different actions. Missing or incompatible forms remain unavailable. No firmware binary is required for discovery.

**Expandable network tree** · On Windows and the LAN dashboard, select Devices in the Overview or Internet network path to expand the tree. Filter by connection or select a node for details. Select Devices again to collapse it.

**Background printer alerts** · Windows desktop checks while signed in, including when minimized. The Windows LAN launcher, Pi and Docker dashboard check while running. Every five minutes the host checks for low toner or supply (20% or less), paper shortages, jams and offline printers. The APK uses manual checks only.

Open the LAN dashboard and choose **Enable browser notifications** to receive desktop browser alerts. Allow notifications for this HTTPS site. The dashboard shows alerts even if browser notifications are blocked. Keep a signed-in tab open. The host continues sampling when the tab closes, but browser delivery stops when the session expires. [Printer instructions](PRINTING.md)

**Android** · Open Devices → Printers → Refresh printers. Discovery, toner checks and controls are user-initiated. No printer tasks run in the background.

**Windows navigation** · The active icon stays highlighted and the page name appears in the toolbar. Hover over an icon or focus it with Tab for a label. Use the eye button to reveal or hide a password.

## Downloads · v1.1.3

Open **Internet → WAN performance assessment** for throughput, loss, jitter and bufferbloat graphs. The active test leaves routing alone. Comparing links in failover mode temporarily switches the network on Windows and Pi.

| Platform | Download |
| --- | --- |
| Windows 11 | [Desktop](https://github.com/RafaelTechHub/MyXiaomiRouter/releases/download/v1.1.3/MyXiaomiRouter.exe) · [LAN dashboard](https://github.com/RafaelTechHub/MyXiaomiRouter/releases/download/v1.1.3/MyXiaomiRouter-LAN.exe) |
| Android 8+ | [APK · 0.30.0 preview](https://github.com/RafaelTechHub/MyXiaomiRouter/releases/download/v1.1.3/MyXiaomiRouter-Android.apk) |
| Raspberry Pi | [Native package](https://github.com/RafaelTechHub/MyXiaomiRouter/releases/download/v1.1.3/MyXiaomiRouter-Pi.tar.gz) · [Docker bundle](https://github.com/RafaelTechHub/MyXiaomiRouter/releases/download/v1.1.3/MyXiaomiRouter-Pi-Docker-bundle.tar) |
| Docker ARM64 | [Image archive](https://github.com/RafaelTechHub/MyXiaomiRouter/releases/download/v1.1.3/MyXiaomiRouter-linux-arm64.tar.gz) · [SHA-256 checksums](https://github.com/RafaelTechHub/MyXiaomiRouter/releases/download/v1.1.3/SHA256SUMS.txt) |

```sh
docker pull ghcr.io/rafaeltechhub/myxiaomirouter:latest
```

The [Android preview](android/README.md) connects directly to the router. It has its own version and a smaller feature set than the desktop and LAN apps.

This independent English-language router manager includes a native Windows application and an optional HTTPS dashboard for phones and computers on a trusted LAN. Xiaomi BE6500 (RN02) China firmware 1.0.64 is the validated configuration target. Other compatible firmware uses per-setting detection.

## Connecting to your router

Use the firmware already running on your router. No local ROM file, flashing, SSH or custom firmware is required. The app signs in through Xiaomi’s built-in web management service and reads its local APIs and selected management pages. Compatibility depends on that service. A router that uses another login flow may not connect.

1. Choose **Find routers** on Windows or Android. On LAN/Pi, pair first, then use **Find routers** on the profile screen. Discovery asks nearby UPnP gateways to advertise themselves. It sends no passwords. Verify the address independently before signing in. If no advertisement arrives, use the address manually. The browser only permits profiles saved on its host.
2. After signing in, use **Overview → Show feature table** (Android **Router**) to check support. Firmware checks contact Xiaomi only when requested. A newer firmware version can put the app into read-only mode.
3. Open **Devices**. Filter by connection type, select a node and edit its name. Names follow the MAC address within one router IP. Desktop and LAN share names when running under the same local data directory. Android saves names on the phone. A randomized MAC address may need another nickname.
4. On Windows and LAN/Pi, use **Wireless → Pair devices** to show a QR code for a particular network. A shared network name leaves band choice to the router and client. To choose a band, set distinct names first. This can disconnect existing clients. Filtering the map never moves a device.

   **Keep one SSID on Windows.** Go to **Wireless → Pair devices → Read Windows band preference**. On supported adapters, choose Automatic, Prefer 2.4 GHz or Prefer 5 GHz and apply to this PC. This driver preference affects every Wi-Fi network on the PC and can restart Wi-Fi. It cannot lock a phone or smart device to a band. Use the same menu to restore Automatic.
5. On Wireless, use **Show** only in private. The app fills a password only when the router supplies one. On LAN, a masked placeholder keeps the saved value on the host until you explicitly reveal it. Use trusted HTTPS when handling credentials.

## Live monitoring and troubleshooting

### Network health · v1.1.3

Open **Dashboard → Network health** on Windows, **Health** on the LAN or Raspberry Pi dashboard, or **Home → Network health → History and diagnostics** on Android.

![Simulated 24-hour readiness graph showing a monitoring gap, a recovered WAN1 and a currently disconnected WAN2](docs/screenshots/network-health.png)

#### Native WAN monitoring

Open **Network health** to see the measurement source for each WAN. All versions check normal authenticated status replies for an existing mwan3 interface report. Detection is automatic and read-only. The app never enables the tracker, restarts networking or requests shell access.

![Simulated router tracker results showing all three metrics on WAN1 and missing jitter on WAN2](docs/screenshots/native-wan.png)

This simulated example shows two levels of support. WAN1 supplies a complete sample, so the router tracker provides its measured score. WAN2 supplies loss and latency only. The app displays both fields and keeps the usual fallback checks. It never derives jitter from an average or treats a missing value as zero.

- The parser recognizes **interfaces** under the reply, its **mwan3** object or corresponding **info** and **multiwan** sections. It maps **wan** and **wan_2** independently. It looks for a running, online interface with an age of at most 60 seconds and an up public IPv4 target in **track_ip**. Loss is expressed in percent, latency and optional jitter in milliseconds.
- **No fresh native metrics** means the current response lacks a usable sample. It does not mean the WAN is down. The standard checks below still depend on firmware and routing support.
- A physical BE6500 RN02 running 1.0.64 exposed availability but no native quality readings through its normal management replies. Native parsing was tested with simulated interface reports. No router model has yet been confirmed to expose a complete native report through this interface.

#### Automatic internet checks

On the BE6500 RN02 with firmware 1.0.64, automatic checks start during signed-in monitoring and repeat about every four minutes. **Pause automatic checks** under Network health to keep just the local readiness history. Windows and the LAN dashboard share this preference when they use the same data folder.

| Routing state | Automatic coverage |
| --- | --- |
| WAN1 preferred or WAN2 preferred | The router checks availability on both links. The app measures loss, latency and jitter over the current route. |
| Failover | When the router reports a new active WAN, the next verified measurement follows that link. |
| Load balancing | The router checks both links. The app leaves performance unassigned because a flow could use either line. |

No automatic test changes preferences, creates a device rule or runs a speed test. **Router reports online** describes availability only. This firmware does not expose separate loss or timing measurements for a standby line. A VPN, different gateway, interrupted session or blocked probes may also prevent a performance measurement.

Windows, LAN and Pi use HTTPS and short ping samples to Cloudflare and Google. Android checks only on Home while the app is visible, on verified Wi-Fi and outside Battery Saver. It checks the public IPv4 exit with ipify and limits the sample to five pings per target. No Android background worker is scheduled.

#### Measure internet quality

On supported BE6500 firmware, choose **Measure active WAN** for a read-only check in single-WAN or failover mode. Choose **Measure both WANs** for a comparison. Android labels these actions **Test active WAN** and **Test both WANs**. Keep the app open until it verifies routing cleanup.

**Testing both links may interrupt connections.** Windows, LAN and Pi temporarily change the preferred connection for all devices in failover mode. In load balancing they use a temporary device rule. Android attempts a phone-only rule. If route isolation cannot be verified, the comparison is discarded.

Windows and server apps check HTTPS to Google and Cloudflare and send ten IPv4 pings per target plus a local router check. Android uses ipify and phone-based probes. Results reflect the host running the test. A missed ping can indicate filtering or a busy target. Repeat a short test before drawing conclusions about your ISP.

**Measured scores** start with IPv4 readiness. Each percentage point of packet loss subtracts 5 points (maximum 50). Latency above 40 ms costs one point per 4 ms (maximum 25). Jitter above 5 ms costs one point per millisecond (maximum 25). A confirmed outage scores zero. Inconclusive tests leave readiness separate from measured status. Measurements affect the current score for up to five minutes. Manual tests are separate from automatic local sampling.

#### Read the history

The example shows IPv4 readiness without an active internet test. Each bar averages observed scores over one of 24 intervals in the selected day, week or 30-day window. The simulated example shows why a current score of zero can appear alongside a taller bar. WAN2 was connected for part of the last hour.

- **Read the score.** A connected link earns 40 points, an IPv4 address adds 35, a gateway adds 10 and DNS adds 15. A disconnected link scores zero. Dual WAN averages both links equally, regardless of traffic weights. An unknown link leaves the combined score unavailable. A score of 100 cannot verify internet access.
- **Investigate a drop.** Check the link timeline and confidence labels. A recorded link loss points to the cable, port or modem. If both links stay up, compare a wired client with Wi-Fi, then use the DNS benchmark and WAN performance tests. A sampling gap leaves connectivity unknown.
- **Keep history locally.** Choose 1, 7, 30 or 90 days of retention. The default is 30 days. Android applies this choice to the phone’s history across routers. Windows and the dashboard apply it per router address. Shortening retention removes older readings. Histories stay on each host and are excluded from name sync.

Automatic sampling uses read-only router requests about once per minute during a signed-in session. Busy tasks may delay samples. Android pauses in the background. Browser monitoring ends on sign-out or session expiry, even on an always-on Pi. Sampling never starts an external speed test or changes routing. Scores expire after five minutes without a fresh reading. Select a time range again to reload the chart.

Select **Live traffic & health** on the LAN dashboard or **Overview** on Windows. The chart samples the router's aggregate upload and download speeds every five seconds, keeping up to 60 samples in memory. It is not a speed test. Switching pages or refreshing starts a new chart. Background browser tabs pause sampling. Graph updates do not extend the administrator session.

**Network health** checks a snapshot of Xiaomi settings and suggests what to investigate. It does not change configuration or prove internet access. Select **Devices** for the five busiest clients at the last refresh. Client counters can include local traffic.

The Pi dashboard shows the service's resident RAM, app files, stored profiles and certificate pins, and remaining shared storage. Use **Refresh** to update the readings. Native installations include the virtual environment in app storage. Docker measurements exclude base image layers and installed system packages. See [Pi controls](PI.md) for host diagnostics.

Use **Light / dark** in the Windows manager or launcher. The browser supports **System**, **Light** and **Dark** and saves your choice locally.

### WAN performance assessment

On Windows or LAN/Pi use **Internet → WAN performance assessment**. Test from a wired host to minimize Wi-Fi effects. The LAN dashboard measures the host connection, even when viewed on a phone.

* **Assess active WAN** checks the current failover or single-WAN route without changing router settings.
* **Compare WAN1 and WAN2** tests sequentially after confirmation. In failover mode, it temporarily changes the preferred link for **all devices**. In load balancing, it temporarily routes the host through each WAN and verifies distinct exits with ipify. Existing host rules block the latter test. Both modes attempt cleanup and check routing afterward. Keep the app open. If restoration is unconfirmed, inspect Multi-WAN and device policies before retrying.
* Each WAN uses up to about 560 MB of synthetic Cloudflare HTTPS payload. The report compares a single connection with four simultaneous connections. It samples IPv4 ping to the router, Cloudflare and Google at idle and under download/upload load. P95 is the 95th percentile round-trip time. Jitter is the mean absolute change between adjacent successful replies. Bufferbloat is estimated as the change in median delay under load. Fewer than five replies yields no delay estimate. A positive delta can include Wi-Fi or server congestion. Recommendations are heuristics and never change settings.
* Android runs from the phone’s Wi-Fi. In failover it assesses the active link. In load balancing it can compare both links via temporary phone policies. See the Android guide.

### Run a speed test

Choose **Internet → Run speed test**. After confirmation the app uses four HTTPS connections to [Cloudflare's measurement service](https://github.com/cloudflare/speedtest). It times actual transfers, reports aggregate Mbps and measures median HTTPS latency and variation over five requests. The test uses up to about 560 MB of payload, plus protocol overhead. **Stop test** cancels outstanding work as connections return.

The test runs on the Windows or Pi host. Its CPU, Wi-Fi, Ethernet and routing policy can limit the result. A phone viewing the LAN dashboard controls the host test. The result does not measure the phone's Wi-Fi speed or prove how traffic splits between WANs. No DNS or routing changes are made.

## Wi-Fi pairing and English labels

Open **Wireless → Pair devices · QR and WPS**. In the LAN dashboard, start with **All settings & tests**, or **Router details → Wireless** on compatible unvalidated models.

- **Show Wi-Fi QR** asks before reading the saved Wi-Fi password on a validated router. Scan the code with a phone camera and choose **Hide QR code** afterward. Anyone who can see the code can recover the password.
- **Enter Wi-Fi details** and **Guest Wi-Fi QR** generate a code locally from the existing network name, security and password. A guest code requires a separate guest network. Generating a code does not create that network or isolate visitors.
- Opening the pairing screen checks the authenticated Wi-Fi page for a compatible WPS push-button form. The app offers **Start WPS pairing** only when it recognizes one. Confirm only with your device ready, as nearby devices could join during the pairing window. Check **Devices** afterward. RN02 firmware 1.0.64 did not advertise a compatible form. WPS support has been tested with simulated forms only.

In **System → Load time zones**, the current zone is selected by default. Cities and offsets identify the router's options. The router supplies the seasonal rules. **Ethernet ports** translates built-in gaming and aggregation assignments while preserving custom names.

## Connected devices and connection history

In the desktop app or the LAN dashboard's full settings, open **Overview** or **Devices**. Select a device under Ethernet, 2.4 GHz, 5 GHz or Other to see its addresses, internet permission, traffic rates and connection time when available. **Refresh** updates the snapshot. The branches represent connection types and do not identify physical switches or access points.

Choose **Show disconnect history** for events matching the selected MAC address. For all devices, open **System → Read router logs** and filter by Wi-Fi, Channel or WAN. Times come from the router. The app reads supported events from retained logs in memory. Roaming, sleep and changes to a device's private MAC address can affect this history. Keep raw system log downloads private because they may contain passwords.

## [Release v1.1.3](https://github.com/RafaelTechHub/MyXiaomiRouter/releases/tag/v1.1.3)

[Network health](#live-monitoring-and-troubleshooting) now detects [native WAN measurements](#native-wan-monitoring) and falls back to [automatic checks](#automatic-internet-checks) without changing routes.

### Sync WAN and device names

1. Run one LAN dashboard or Raspberry Pi server at a stable private IPv4 address on port 8443. Sign in to your router and open **Name sync → Create sync code**. Keep this host available. Verify the dashboard HTTPS fingerprint first.
2. On Android, sign in to the same router and select **Router → Name sync → Scan QR code**. Point the camera at the dashboard QR, check the hub address and confirm. The phone decodes frames locally and closes the camera after scanning. Select **Hide codes** on the dashboard when done.
3. To pair manually on another installation connected to the same router IP, enter that private code under **Name sync** on Windows, **Router → Name sync** on Android or **Name sync → Join another hub** on another dashboard. Windows and its own LAN dashboard already share a data directory under the same user. Browsers using the same dashboard need no extra pairing.
4. Rename a WAN or device normally. Names sync over pinned HTTPS. The hub keeps its existing names on the initial merge, including resets. Other local names are imported. Later changes are applied in arrival order, including edits queued offline. Clearing a name propagates a reset. Randomized device MACs appear as separate devices.

The code grants ongoing read and write access to WAN labels, device nicknames and their MAC addresses for one router. Keep it private. It cannot log in to the router. Use **Revoke all sync codes** on the hub to end access, then disconnect and pair again on each client. A changed host IP or expired certificate requires a new code. Keep the app data directory and backups private. The SQLite database contains local names, pending changes, sync credentials and the hub's TLS identity. Existing JSON name files are imported when a router first writes to the database.

Desktop and server clients check every 30 seconds. Android checks when connected and in the foreground every minute. Edits trigger a sync attempt. Reopen an active settings form to see incoming changes without losing unsaved edits. No cloud account or Android background service is needed.

**WAN display names** · Choose **Name WAN1** or **Name WAN2** under the network path in Overview. On Android, open Internet → Connection names. Enter up to 24 characters or leave the name blank to reset it. Names are separate for each router address and can sync with paired installations. Names appear alongside the WAN numbers in routing options, DNS benchmarks, speed tests, performance charts and failover instructions. Compact charts shorten long names. A combined speed test still follows the current network route. No router configuration changes.

**Configuration forms** · On Windows, Tab scrolls the selected control into view. On Android, open Router → Advanced settings and tap a row to edit it. LAN and Raspberry Pi stack labels above fields on narrow screens.

**Network map** — Open Connected devices (Devices on Android) to see all clients together. Select a node for details or filter by connection. Icons suggest device types from names and fall back to the connection type when a name is unfamiliar. Use the MAC address to confirm identity.

**Upgrading from v1.0.6 or earlier on Windows?** Download each Windows app you use and replace the old executable once. Your profiles and saved logins stay in place. Future stable updates install automatically while the app is running and take effect when you reopen it.

- [Windows update controls and rollback](#automatic-windows-application-updates)
- [Raspberry Pi setup and nightly Docker updates](#raspberry-pi-automatic-image-updates)
- [Direct GHCR pull](#pull-from-github-container-registry)

### Download for Windows 11 x64

Download [MyXiaomiRouter.exe](https://github.com/RafaelTechHub/MyXiaomiRouter/releases/latest/download/MyXiaomiRouter.exe) for the desktop or [MyXiaomiRouter-LAN.exe](https://github.com/RafaelTechHub/MyXiaomiRouter/releases/latest/download/MyXiaomiRouter-LAN.exe) for browser access. Both run on Windows without a separate Python installation. The [latest release](https://github.com/RafaelTechHub/MyXiaomiRouter/releases/latest) includes SHA-256 checksums.

### Automatic Windows application updates

Starting with **v1.0.7**, the desktop manager and LAN launcher each update their own executable. Keep each executable in a folder your Windows account can write to. The updater needs enough space for the download and a backup.

- **Updates → Automatically download and install** is on by default. The packaged app checks the public GitHub release API shortly after launch and once every 24 hours while running. Disable this option separately in each app for offline-only use. The app still works if GitHub is unavailable.
- **Updates → Check for updates now** runs a manual check even with automatic updates disabled. The first menu line shows the status. Only newer stable releases are eligible.
- The updater verifies the matching Windows asset against GitHub's SHA-256 digest and the release checksum file, then runs its packaged self-test. These checks rely on the official GitHub repository. They are not an independent publisher signature.
- The new file is installed in the background. The running version stays open, including ongoing router operations and LAN sessions. **Close and reopen** to use the new version. Restarting LAN sharing generates a fresh dashboard pairing code. A name hub keeps its HTTPS identity across restarts. Verify the fingerprint before pairing.
- Profiles, certificate pins and update preferences remain in **%LOCALAPPDATA%/MyXiaomiRouter**. Saved passwords remain in Windows Credential Manager. The updater sends no router address or password to GitHub and does not change router firmware.
- If installation fails, check write access and free disk space, then retry. The previous executable is kept beside the application as **.previous.exe** or **.vX.Y.Z.previous.exe**. To roll back, close the app and run that backup. Automatic updates stay paused when running a backup. To restore the original filename, turn off automatic updates in the current build first, close it, then move it aside and rename the backup.

For maintainers, set the VERSION constant in windows_updates.py to the exact stable release tag before packaging both apps. Publish both executables and SHA256SUMS.txt together, with one SHA-256 hash and filename per line.

### Download for Raspberry Pi OS (64-bit)

Choose one deployment per Pi. All options run the dashboard without a Windows PC.

- **Direct registry pull** — [pull the public ARM64 image from GHCR](#pull-from-github-container-registry) with Docker. No GitHub login is required.

- **Docker or Podman** — download the [complete ARM64 bundle](https://github.com/RafaelTechHub/MyXiaomiRouter/releases/latest/download/MyXiaomiRouter-Pi-Docker-bundle.tar) for the image, checksum, Compose file, Podman Quadlet and instructions. If you already have a deployment configuration, the [standalone Docker image](https://github.com/RafaelTechHub/MyXiaomiRouter/releases/latest/download/MyXiaomiRouter-linux-arm64.tar.gz) is also available.
- **Native service** — download [MyXiaomiRouter-Pi.tar.gz](https://github.com/RafaelTechHub/MyXiaomiRouter/releases/latest/download/MyXiaomiRouter-Pi.tar.gz) and follow the [Pi installation guide](PI.md). The installer needs internet access and enables the systemd service at boot.

## Raspberry Pi automatic image updates

On 64-bit Raspberry Pi OS with Docker Engine and Python 3 installed, [download the Docker bundle](https://github.com/RafaelTechHub/MyXiaomiRouter/releases/latest/download/MyXiaomiRouter-Pi-Docker-bundle.tar). For a **new installation**, run these commands on the Pi from the download directory. Substitute the Pi's reserved LAN IPv4 address for the example. Use a trusted LAN and keep TCP 8443 off the public internet.

```sh
mkdir myxiaomi
tar -xf MyXiaomiRouter-Pi-Docker-bundle.tar -C myxiaomi
cd myxiaomi
hostname -I
sudo sh setup-pi.sh 192.168.31.50
sudo docker exec -it myxiaomi python pi_server.py pair
```

The installer verifies the bundled image, starts Docker at boot, starts the dashboard and enables the update timer after HTTPS is healthy. Verify the certificate fingerprint before pairing. For single-use QR administrator login, run `sudo docker exec -it myxiaomi python pi_server.py login` in a private terminal.

**Already using Docker?** Extract the current bundle in a new directory. Keep your existing container and volume. Run only the update installer below with the container name from `sudo docker ps`. For Compose, set `MYXIAOMI_IMAGE=ghcr.io/rafaeltechhub/myxiaomirouter:latest` in your original project’s .env and use the current compose.yaml there too, so manual restarts use the same image. The installer supports the standard host-network Docker and Compose layouts, one installation per Pi. Customized deployments, Podman Quadlet and native systemd installations need their own update process.

```sh
sudo docker ps --format '{{.Names}}'
sudo sh container/install-updates.sh myxiaomi
```

### How updates work

- The host checks the public ARM64 `latest` tag every night between 04:00 and 04:15 local time. It skips stopped containers and unchanged images. New stable GitHub releases publish the verified ARM64 archive to GHCR. A registry outage leaves the running version in place.
- From v1.0.6, the dashboard defers updates while a browser session, pairing request or login QR is active. Sign out when finished. The first upgrade from v1.0.5 lacks this check. Stop any active tests and restore the adaptive balancing baseline before that upgrade.
- Router settings stay on the router. The host keeps the same LAN address and named volume for profiles and certificate pins. It copies the volume contents into a private directory under `/var/lib/myxiaomi-update/` before replacement. If the HTTPS check fails, it attempts to restart the previous image on the same volume. Backups are kept for manual recovery. Review their disk usage periodically. Never use `docker compose down -v` to update.
- Restarting briefly disconnects the dashboard and rotates its pairing code. Name hubs retain their certificate. Verify the new fingerprint and pair again. In-memory sessions and ongoing browser tasks do not transfer.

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

## Docker installation and automatic startup

Use 64-bit Raspberry Pi OS with Docker Engine installed. The Compose options also require the Docker Compose plugin. Reserve a LAN IPv4 address for the Pi. The dashboard uses host networking on TCP 8443. Keep this port on your trusted LAN and do not forward it to the internet. If switching from the native service, stop and disable that service first to prevent a port conflict at boot.

### Pull from GitHub Container Registry

For a new installation, use the commands below on a 64-bit Pi with Docker Engine. This method works without Compose. Replace `192.168.31.50` with the **Pi’s LAN IPv4 address** from `hostname -I`. If you already use Compose, follow the [Compose instructions](#docker-compose-from-ghcr) instead of starting a second container.

```sh
sudo systemctl enable --now docker
sudo docker pull ghcr.io/rafaeltechhub/myxiaomirouter:v1.1.3
sudo docker run -d --name myxiaomi --network host --restart unless-stopped \
  --stop-timeout 90 --cap-drop ALL --security-opt no-new-privileges:true \
  -e LAN_ADDRESS=192.168.31.50 \
  -v myxiaomi-data:/var/lib/myxiaomi \
  --tmpfs /run/myxiaomi:mode=0700,uid=10001,gid=10001 \
  ghcr.io/rafaeltechhub/myxiaomirouter:v1.1.3
sudo docker ps --filter name=myxiaomi
sudo docker exec -it myxiaomi python pi_server.py pair
```

Open the ordinary pairing QR and compare the browser certificate fingerprint with the terminal. Stop if you cannot verify it. For a single-use administrator QR, run this in a private terminal and scan within 90 seconds.

```sh
sudo docker exec -it myxiaomi python pi_server.py login
```

Docker starts the container at boot unless you manually stop it with `sudo docker stop myxiaomi`. Resume with `sudo docker start myxiaomi`. Restarting rotates the certificate and pairing code. The named volume preserves router profiles.

The version tag above pins the release. To follow the newest published image, use `ghcr.io/rafaeltechhub/myxiaomirouter:latest` in both commands. Pulling alone leaves the running container unchanged. To update a standalone installation, pull the desired tag first, stop and remove the old container with `sudo docker stop myxiaomi` and `sudo docker rm myxiaomi`, then repeat the run command with the same volume and address.

### Docker Compose from GHCR

Use the current [compose.yaml](compose.yaml) from this repository. In a new directory, set the Pi address and image as follows. Existing installations should keep their original Compose project directory and volume. Update the Compose file and edit the two values in the existing `.env` instead of replacing it.

```sh
sudo systemctl enable --now docker
curl -fsSLO https://raw.githubusercontent.com/RafaelTechHub/MyXiaomiRouter/main/compose.yaml
printf 'LAN_ADDRESS=192.168.31.50\nMYXIAOMI_IMAGE=ghcr.io/rafaeltechhub/myxiaomirouter:v1.1.3\n' > .env
sudo docker pull ghcr.io/rafaeltechhub/myxiaomirouter:v1.1.3
sudo docker compose up -d
sudo docker compose ps
sudo docker compose exec myxiaomi python pi_server.py pair
```

The Compose file requires a locally available image. For updates, pull the desired tag, update `MYXIAOMI_IMAGE` if the tag changed, then repeat `sudo docker compose up -d`.

### Offline Docker Compose bundle

1. Copy the bundle to the Pi. From the download directory, extract it and verify the image before loading it.

   ```sh
   mkdir -p myxiaomi-docker
   tar -xf MyXiaomiRouter-Pi-Docker-bundle.tar -C myxiaomi-docker
   cd myxiaomi-docker
   sha256sum -c MyXiaomiRouter-linux-arm64.tar.gz.sha256
   sudo systemctl enable --now docker
   sudo docker load -i MyXiaomiRouter-linux-arm64.tar.gz
   hostname -I
   ```

2. Replace the example below with **the Pi’s LAN address**. Run these commands in the extracted directory. The first command writes the Compose configuration variable to `.env`.

   ```sh
   printf 'LAN_ADDRESS=192.168.31.50\n' > .env
   sudo docker compose up -d
   sudo docker compose ps
   sudo docker compose exec myxiaomi python pi_server.py pair
   ```

3. Scan the ordinary QR on the same LAN. Compare the browser certificate’s SHA-256 fingerprint with the terminal before entering anything. Stop if you cannot verify it. Use the displayed pairing code, or run the following in a private terminal for direct admin login.

   ```sh
   sudo docker compose exec myxiaomi python pi_server.py login
   ```

   Enter the router password at the prompt. Scan the new QR within 90 seconds. Anyone who scans it first gets administrator access. Keep it private.

**Automatic startup.** Docker starts at boot. The supplied `restart: unless-stopped` policy restarts the dashboard after a process exit or Pi reboot unless you stopped it manually. Each restart changes the certificate and pairing code. Router profiles persist in a named volume. Check `sudo docker compose ps` after boot. An unhealthy status alone does not trigger a restart.

- Pause automatic startup with `sudo docker compose stop`. Resume with `sudo docker compose up -d`.
- If the Pi’s address changes, update `.env` and run `sudo docker compose up -d` again.
- For Podman boot startup, follow the [Quadlet instructions](container/README.md#podman-with-systemd).

The ARM64 image was tested under QEMU with Podman. Startup tests used a Linux VM. Physical Pi boot and Docker Engine startup remain unverified.

## Run the LAN browser app

**Start on the Windows PC.** Download and double-click `MyXiaomiRouter-LAN.exe`. You only need a browser on your phone or second computer. You can also open the dashboard on the Windows PC itself. The desktop manager does not need to be running.

### Sign in by QR

The ordinary QR opens the pairing page. **Sign in by QR** creates a private link that opens the dashboard with administrator access. Anyone who scans it first can manage the router. Keep the login QR private and avoid screenshots.

1. Connect your phone to the same trusted LAN. On Windows, select the PC’s LAN address and click **Start HTTPS sharing**. On a Pi, run the **pair** command in the [installation guide](PI.md).
2. Scan the ordinary QR with your phone camera. Open it in a browser with cookies and JavaScript enabled. Compare the browser certificate’s SHA-256 fingerprint with the one shown on the host. Stop if you cannot verify it. Repeat this check after a server restart.
3. On Windows, click **Sign in by QR**, choose the router if prompted, and enter its administrator password on the PC. On a Pi, run the following in a private terminal and enter the password when prompted.

   ~~~sh
   sudo /opt/myxiaomi/venv/bin/python /opt/myxiaomi/pi_server.py login
   ~~~

4. Scan the **new QR** in the same phone browser within **90 seconds**. The dashboard opens without a pairing code. The link works once. Generate another if it expires, or click **Cancel login QR** on Windows to revoke it.
5. Sign out when finished. Sessions expire after 15 minutes of inactivity.

### Pair manually on Windows

1. **Choose the PC address.** Select the Ethernet or Wi-Fi address on the Xiaomi network. The launcher tries to select it automatically. Avoid WSL, Hyper-V and VPN adapters. The router address (usually `192.168.31.1`) belongs on the sign-in screen.
2. **Start the server.** Click **Start HTTPS sharing** and wait for **Local HTTPS verified on this PC**. Keep the launcher open and the PC awake. The browser does not open automatically.
3. **Open the address.** On the same trusted LAN, scan the launcher QR code with your phone camera. Windows generates it offline after the local check. It contains only the HTTPS address. You still need the separate pairing code. Alternatively, click **Copy URL** and paste it into a browser on the PC, or enter the displayed address on a phone connected to the same trusted LAN. Include `https://` and `:8443`. For example, if the launcher shows `192.168.31.50`, open `https://192.168.31.50:8443`. Always use the address shown by your own launcher.
4. **Verify and pair.** Each start generates a new dashboard pairing code. Name hubs keep their self-signed certificate across restarts. Compare the certificate's SHA-256 fingerprint in the browser with the launcher before entering anything. If the fingerprints differ or the browser cannot display one, stop and use the native desktop app. On Windows, click **Copy pairing code** in the launcher and paste it into the browser with **Ctrl+V**. On a phone, type the displayed code or use **Sign in by QR**.
5. **Sign in.** Choose the default Xiaomi address or a profile saved in the desktop app, the LAN launcher or the Pi service. Enter the router administrator password. The browser cannot retrieve a saved Windows login. Browser-to-PC traffic uses HTTPS. The PC-to-router connection follows the selected profile.
6. **Finish.** Stop automatic balancing and restore the baseline if active. Sign out of the dashboard and click **Stop sharing** to invalidate the pairing code. Closing a browser tab alone leaves the server running. Sessions expire after 15 minutes without requests.

### Troubleshooting LAN access

**Forbidden after submitting a form.** Close older launchers, start the updated build, and open the current HTTPS address in a fresh browser tab. Use the exact IP and port shown. Avoid embedded preview browsers. After a restart, verify the new certificate and use the new pairing code.

| What happens | What to check |
| --- | --- |
| The launcher shows the wrong network | Click **Refresh addresses** after connecting to the Xiaomi network. Select the PC address on that network. |
| Port 8443 is in use | Close any other running LAN launcher, then start sharing again. |
| The page does not open on the Windows PC | Click **Check server**. If it fails, stop sharing, refresh addresses and restart. Copy the new URL. |
| The PC works but the phone times out | **Check server** verifies only the PC. Check that the phone uses the same LAN, guest isolation is not separating the devices, and Windows Firewall permits inbound TCP 8443 for this executable on the active **Private** profile from the local subnet. A Public-only rule does not apply to a Private network. |
| Pairing fails after a restart | Recheck the certificate and use the current code. The pairing code and router password are separate. |

Use a trusted private network. The launcher does not change firewall settings. Do not disable Windows Firewall or forward port 8443 to the internet.

### Optional Windows self-test

From PowerShell in the folder containing the downloaded executable, run the following command.

```powershell
(Start-Process -FilePath .\MyXiaomiRouter-LAN.exe -ArgumentList '--self-test' -Wait -PassThru).ExitCode
```

Exit code `0` means the packaged app started a temporary loopback HTTPS server, verified the certificate and pairing page, and stopped. This test leaves sharing off. To run normally, double-click the executable without arguments.

## Desktop and routing

Open Internet for the network diagram. A connected Ethernet link can still have no reported IPv4 address. IPv6 status is shown independently. In failover mode the router keeps its saved line capacities but does not use them as traffic weights. The app hides those fields until load balancing is selected. Under Multi-WAN, choose Prefer WAN1 or Prefer WAN2 to turn off load balancing while keeping the other connection as backup. The app verifies the policy and separately reports the active link. Disable dual WAN releases the second port.

### Build from source

Install Python 3.15 on Windows and run the following in PowerShell from the project directory.

```powershell
.\build.ps1
```

The build installs dependencies into a virtual environment, runs tests, packages both programs in `dist` and checks the LAN server over loopback HTTPS. This source repository excludes firmware, executables, local profiles and credentials.

Open `dist/MyXiaomiRouter.exe` after building. The standalone build needs neither Python nor internet access. Sign in at 192.168.31.1 or enter another private LAN IPv4 address. The optional saved password lives in Windows Credential Manager under MyXiaomiRouter/<address>. Disconnect and select Forget saved login to remove it. Disconnect closes the local session. Xiaomi handles router-side expiration.

## Advanced browser controls

Select **All settings & tests** on the paired dashboard. Use the sidebar on a PC or choose a page and tap **Go** on a phone. Available sections follow the router response. The browser uses the same 27 configuration and diagnostic screens as the Windows app, including WAN, Wi-Fi, VPN, QoS, forwarding, schedules, recovery and firmware tools. Changes that need confirmation display a separate review page.

- **DNS benchmark** runs probes from the Windows or Raspberry Pi host. Testing both uplinks can switch the entire network temporarily. Review the individual WAN results before applying any DNS changes.
- **Adaptive balancing** uses the host's temporary routing rule. Automatic mode affects all clients. Keep the page open and the PC awake. The page refreshes while monitoring. Stop and restore the original weights before navigating away. Signing out, stopping the launcher or session expiry also attempts cleanup. Closing a tab alone does not stop the server immediately.
- **Failover test** guides the operator through interrupting upstream internet and restoring service. Keep the Ethernet connection up for the upstream test.
- **Backup and logs** produce session-specific downloads. Save them privately before leaving the page. Uploads are staged in a temporary folder on the dashboard host. Automatic cleanup runs when leaving that screen or ending the session. Review the installed version after firmware operations.

Only one browser session can manage a router at a time. Avoid simultaneous edits from other management tools. Manage profiles and certificate trust on the host. The Windows launcher has a **Router profiles** button. After pairing with a code, **Switch router** returns to the profile picker when multiple routers are saved. Each router requires a fresh login. A single-use login QR is restricted to one router. The browser does not retrieve saved administrator passwords. Share the pairing code only with trusted administrators. Both executables are unsigned.

The 27-screen browser regression uses simulated responses. Physical phone access and live browser configuration writes remain unverified.

## Managing multiple routers

1. Enter a router's private LAN IPv4 address, choose the transport and click **Save profile**. Give it a name such as Home or Office. Saving the same address updates the label and HTTPS preference.
2. Choose a saved router or **New router** in the sign-in list. Check the address before connecting. Changing the address clears the password field and the save-login checkbox.
3. Click **Connect**. After authentication the Windows header displays the hardware identifier and firmware version reported by the router. **Refresh** repeats detection and updates the menu when capabilities change.
4. Use **Switch / disconnect** to close the session before choosing another router. Only one router is connected at a time. Wait for adaptive balancing to finish restoring its baseline.

Profiles are stored in %LOCALAPPDATA%/MyXiaomiRouter/routers.json with an address, display name and HTTPS preference. **Remove** deletes the profile only. **Forget saved login** deletes the address's Credential Manager entry separately. Certificate pins continue to select HTTPS. Routers on different networks using the same IP share one profile, credential target and pin. Avoid saving a login for a reused address.

### Compatibility

- Xiaomi BE6500 (RN02) firmware 1.0.64 has a configuration adapter. Menu entries also depend on available responses and dual-WAN mode.
- Other models and releases that accept the existing Xiaomi sign-in challenge and return management status open with individually detected settings. Depending on available responses, the app displays identity, connected devices, WAN details, Wi-Fi networks, DHCP and reservations. Firmware installation and routing changes remain unavailable.
- Detection runs after sign-in at the address you supply. Routers using an incompatible login protocol or status interface cannot connect. Compatibility outside RN02 was tested with simulated responses. No alternative hardware or regional firmware has been verified.

## Sign-in options

- For Windows Credential Manager, enter your password and select Save in Windows Credential Manager. On a later sign-in leave the password blank and click Connect. The app reads back each saved login to verify storage. A storage failure shows a warning without discarding the authenticated connection. The Windows library accepts a Unicode string on write and returns UTF-16 bytes on read.
- For HTTPS, choose Review certificate. Compare its SHA-256 fingerprint with a trusted copy before accepting. The app stores the fingerprint in %LOCALAPPDATA%/MyXiaomiRouter per router IP. Reconnect using Use HTTPS. A changed certificate blocks that HTTPS connection. Use Review certificate again only after independently checking the replacement. Management can require HTTPS once you have signed in over a verified HTTPS connection. The app does not follow login redirects or automatically fall back to HTTP.

Use a trusted wired connection. Plain HTTP is available for initial setup. The sign-in challenge hashes the administrator password, but configuration traffic can include session details, Wi-Fi passwords, VPN credentials, ISP logins and backup data. Never expose the management port to the internet.

## Administration

See the [screen comparison and verification notes](PARITY.md). Use **Internet → Check uplinks and DNS** for router diagnostics. Speed test contacts an external service only when selected.

Refresh rereads the router and discards unsaved edits. The interface detects data sources independently. An unavailable control can indicate a rejected read or expired session. Reconnect before retrying. Full configuration requires RN02 firmware 1.0.64. After an upgrade, refresh to detect available controls.

- Overview shows uptime, traffic and identity. Devices searches clients and controls internet access. Internet shows current WAN details.
- Wireless edits SSIDs, security, passwords, visibility and transmit power. Enter the desired Wi-Fi password before saving. Wi-Fi features manages TWT, MLO, automatic channel adjustment, IoT relay and mesh roaming.
- DHCP edits an active /24 or /16 pool, lease time, DNS and gateway. Reservations manages address assignments for known clients. Services controls UPnP and lists mappings. Select multiple clients with Ctrl or Shift to reserve their current addresses.
- WAN settings supports DHCP, static IPv4, PPPoE credentials, service, MTU, DNS, Ethernet negotiation and PPPoE start or stop. IPv6 includes native, DHCPv6, static, PPPoE, passthrough, NAT6 options, firewall and LAN address assignment. Save WAN and LAN IPv6 separately.
- VPN manages the router’s PPTP and L2TP profiles. Select a profile to edit, connect or delete it. Disconnect active profiles before deletion. Automatic connection is available on the current profile. The router does not offer WireGuard or OpenVPN in this form.
- QoS uses Mbps for WAN capacity, KB/s for client limits and percentages for the guest share. Save bandwidth, enable QoS, then select per-device mode if prompted. Device controls appear for clients returned by the router.
- Port forwarding adds or removes TCP, UDP and combined rules. Enter the external port and LAN address. An omitted internal port keeps the same number. For a range, specify the last external port and leave the internal field blank. Reserve the destination address first. Rules can expose services to the internet.
- Firmware provides local image inspection, installation and router configuration backup and restore.

## WAN connection settings

WAN settings shows the active connection above the editable form. For WAN1 the app also reads Xiaomi's IPv4 status to recover the protocol, address, mask and gateway when the configuration reply is incomplete. If both sources omit the protocol, choose a type explicitly. Suggest WAN type is advisory and never edits the form.

DHCP assigns the IPv4 address automatically. Choose Manual DNS to use specific resolvers, or Automatic to accept provider DNS. Saving an IPv4 configuration can interrupt connectivity. The app checks the returned protocol and DNS settings before confirming a change.

## Keeping both WANs on DHCP and Google DNS

In Multi-WAN, **Next mode change** defaults to **DHCP + Google DNS on both**. When enabling dual WAN, selecting a preferred WAN or switching modes, the app checks for DHCP and manual DNS 8.8.8.8 and 8.8.4.4 after the router reloads. If the router drops a setting, the app makes at most one repair request per affected WAN and checks both links again. An incomplete verification prompts a manual review. A saved configuration does not guarantee an upstream DHCP lease.

For other DNS providers use **Preserve existing settings**. Protected Google DHCP configurations are also checked across adaptive weight updates and temporary test restores. The app refuses to replace a reported static or PPPoE configuration. Changes can briefly interrupt the network. These recovery paths have been tested with simulated router responses.

## Adaptive balancing

Open **Internet → Adaptive balancing** while both links are online in load balancing mode. Test once compares both routes. Enable automatic repeats the comparison while signed in, by default 15 minutes after each completed check. Each cycle temporarily routes this PC through each WAN, which can interrupt its connections. Leave the app open until cleanup completes. The app checks public IPv4 via ipify and sends 50 pings per destination to Google, Cloudflare, Quad9 and the local gateway on each route.

Automatic mode affects all devices when it changes weights. Two consecutive degraded cycles with agreement from multiple destinations and a healthy alternative halve the affected line's original weight. The default loss threshold is 3%. Severe latency or jitter can also trigger a reduction. Three consecutive healthy cycles restore the original weights. Changes are at least ten minutes apart.

Use Stop and restore before changing the policy manually. After a crash or failed cleanup, check Multi-WAN for a leftover device rule and verify the original capacities. The app refuses to overwrite an unexpected policy.

## Guided load-balancing test

Open **Internet → Failover test** in the Windows navigation bar, or use **Overview → Failover test**. This optional Windows test checks a WAN1 internet outage while Ethernet stays connected. The app only runs it after confirmation. Other devices may briefly lose access.

1. Start with both uplinks healthy, the PC connected through the Xiaomi gateway and no routing override on the PC. Confirm that you can pause and resume internet service on the WAN1 modem using its own controls. Keep the modem powered and both Ethernet cables connected.
2. Choose **Start guided test**. The app reads the current routing policy and checks both lines. If necessary it temporarily selects load balancing with the saved capacities. DNS and physical port assignments stay unchanged.
3. Wait for the local prompt. Pause WAN1 upstream service, then click **WAN1 paused**. The timeline samples link state, direct Google DNS and a new IPv4 HTTPS connection to Microsoft using Windows curl. Each column is a sample, so gaps between checks can vary while Xiaomi runs its own diagnostics.
4. Resume service at the prompt or within 45 seconds, even if diagnostics are still pending. Select **WAN1 resumed**. **Stop and restore** requests an early stop after any pending network operation. You must resume the modem yourself. The app attempts to restore and verify the original router policy and checks connectivity. If the app loses its connection, verify the policy manually under **Multi-WAN**.

The result is evidence about new IPv4 connections from this PC. It cannot establish uninterrupted sessions, prove the exact path of each packet or guarantee how quickly the router detects every type of outage. A lost Ethernet link, DNS-only failure, missing upstream diagnosis or insufficient samples makes the result inconclusive.

## DNS benchmark

Open **Internet → DNS benchmark** or use the shortcut on WAN settings or WAN2 settings. The default candidates are the IPv4 resolver pairs from Google, Cloudflare and Quad9. Edit the list to compare up to ten servers. Private addresses are diagnostic only. Testing public servers requires connectivity and sends the same five public website names to each selected resolver. No browsing history or router credentials go to DNS providers.

- **Test active WAN** is read-only. For every round, the app checks the Windows next hop and Xiaomi's reported uplink. It rejects ambiguous load balancing or a changed path. Opening the page reads the router’s current policy and active uplink directly. Failover runs use the router’s active WAN and preserve the saved preference. A transparent DNS proxy upstream can still affect results.
- **Test both WANs** requires explicit confirmation, stable failover and successful Xiaomi diagnostics on both lines. It measures the current line, temporarily changes the network-wide WAN preference, verifies the backup is active and measures it. It attempts to restore the original preference even if the second test fails. Keep the app running. This may interrupt all clients. A power loss or unreachable router can prevent restoration. If interrupted or restoration is unconfirmed, check Multi-WAN and restore the original preference once healthy.
- Choose 5, 10 or 20 queries per server. The app sends direct A queries over UDP port 53 with TCP fallback for truncated replies. It counts successful public IPv4 answers and ranks by successes, then median latency and 95th percentile latency. Repeat at different times to assess long-term performance. Cache effects, filtering and ISP interception can affect comparisons.
- **Review WAN1 DNS** and **Review WAN2 DNS** apply independently. Only distinct public servers with all queries successful are eligible. Results expire after five minutes. The active link receives five more queries per selected server before saving. The inactive link uses its recent verified sample without another switch. The router re-applies IPv4 settings, which may disconnect clients. PPPoE requires the ISP password. The app verifies the saved addresses. No Windows DNS settings are changed.

## Mesh map and repeater setup

- In **Overview → Network topology**, choose **Load or refresh map**. Select a node for its model, address and connection details. Use Collapse or Expand to navigate branches. Signing in to a secondary router ends the current session. Verify its address before entering credentials. The app never forwards your login to a node.
- In **Internet → Operating mode → Wireless repeater**, choose **Find networks**. The router supplies the list on demand. Compare bands, channels, security and signal for matching names. Choose **Enter manually** for hidden Wi-Fi. Choosing a different network clears the upstream password.
- Under **Repeater Wi-Fi**, choose **Customize** to set a separate name, security and password. Open networks allow connections without a password. Applying a mode change can disconnect clients. Note the returned address before signing in again.
- Dual WAN blocks repeater setup. The app leaves dual WAN enabled until you explicitly change it. Viewing the map never changes the operating mode.

## Additional RN02 controls

The Windows app groups pages under **Status**, **Internet**, **Wi-Fi**, **Local network**, **Security & QoS** and **System**. Choose a section in the blue bar and then a page underneath. The **Theme** button switches between light and dark without clearing the current form. Sign-in and refresh read the local router only.

- Dynamic DNS supports Oray, No-IP, 3322.org, Alibaba Cloud, Tencent DNSPod, Huawei Cloud, Baidu Cloud, Cloudflare and DynDNS. Creating a profile enables updates. WAN2 is IPv4 only. For edits, load existing non-secret settings and reenter credentials. Cloudflare uses a token. Credentials use the selected management connection. Prefer verified HTTPS. A successful read-back verifies non-secret profile fields, not successful DNS propagation.
- Multi-WAN sets the secondary Ethernet port, load balancing or primary and backup order, reminders, and preferences for listed or manually entered devices. Capacity is in Mbps. Use a ratio no greater than 100 to 1. Select a policy to edit it. WAN2 settings handles IPv4 access and speed. Ethernet ports manages gaming, link aggregation and IPTV. Use a separate management connection before reassigning your current port.
- DMZ exposes one LAN client to unsolicited incoming traffic. Forwarding rules and DMZ are mutually exclusive on this router. No automatic rule removal occurs.
- Access control manages Wi-Fi allow and block lists and management access. Include your device in the allowed list before enabling restrictions. Keep wired access available. System manages the clock, time zone, indicator, private log download, administrator password, restart, shutdown and factory reset. Reset erases router configuration.
- Maintenance loads recurring restart schedules on demand and supports mesh pairing and LAN address changes. Wi-Fi radios edits channel, width, status, compatibility and MU-MIMO. Wireless can join or separate band names. Use DHCP to stop or enable a /24 or /16 pool.
- Cloud updates asks the router to check Xiaomi only when requested. Internet service is required for this option and for DDNS updates. The app rechecks the offer after typed confirmation. Cancellation is available only while downloading. Never interrupt power after installation starts. Reconnect after restart in the same app session to compare versions. An upgrade beyond 1.0.64 will disable configuration writes in this build.

## Management and maintenance

- Management shows HTTPS enforcement, NFC capability, the reported wireless region and Xiaomi log upload. The RN02 China 1.0.64 API lists 89 countries, but the Wi-Fi page disables region selection. Management shows the current region read-only. A rejected region request (1606) does not establish a password problem. The NFC flag is off on the tested RN02 and the app leaves NFC unavailable. A supported firmware must expose both the capability and switch state.
- Diagnostic upload sends logs directly from the router to Xiaomi after confirmation. Use System to save local logs first if you want to inspect them. A new upload can differ from a previously saved log.
- WAN settings and WAN2 settings now include a MAC field, Use this computer and Restore factory MAC. Use only authorized ISP-registered addresses. The app rereads the active interfaces and checks for duplicate addresses.
- Maintenance → Load restart schedules → Repeat → Once schedules the next occurrence of HH:MM in router local time. Verify the router clock before scheduling. A time that has passed runs the following day. No background Windows job is needed.

## Backup and firmware

1. Create a new configuration archive and store it privately. Backup includes Xiaomi’s Wi-Fi, ISP, LAN and router identity sections. Treat the file as sensitive. Review backup uploads the archive to the router before presenting sections to restore. Applying a restore can change passwords, LAN address and connectivity. Reconnect and check the restored settings manually.
2. Inspect an official RN02 release .bin locally. Compare the displayed SHA-256 with an independently trusted digest. The app checks section bounds, model, channel and version. These checks do not authenticate the vendor signature. Supply your own official image. No reinstallation is required to use this app.
3. Installation requires typing the requested confirmation. The app checks the file again, uploads it and requests flashing only after acceptance. Downgrades are blocked. Keep power connected. After the router restarts, sign in again at the same address in the same app session for a version comparison. Matching versions cannot prove a same-version reinstall occurred.

For ordinary writes, the app reads back settings after acceptance and never automatically repeats a write. Failure to confirm can mean a network interruption, a changed session or a masked credential. Refresh before retrying. There is no automatic rollback. A VPN profile read-back cannot establish that the remote service accepts the credentials.

## Verification and development

Authenticated reads on a BE6500 RN02 running China release 1.0.64 loaded 42 data and capability results over HTTPS and the original 24 native screens. The router had no VPN profiles or port rules and QoS was disabled. Populated views, validation, writes, upload sequencing and rejection behavior were exercised with fixtures. The earlier cable-disconnection test verified physical link failover under load balancing. The new upstream outage workflow has only been exercised with simulations. Backup transfers, configuration restore and flashing remain untested. The executable is unsigned. The cloud updater was tested with simulated responses only. No live provider registration, cloud lookup, pairing or power operation was performed. The 168 tests include a temporary Windows Credential Manager entry that is removed afterward. New configuration writes, one-time restarts, uploads and certificate enforcement were tested without applying them to the router. No live diagnostics were sent. Feature parity across all optional hardware combinations is unverified.

The original HDR1 image was preserved. Reassembling the UBI logical blocks exposed the SquashFS volume. Xiaomi’s syslock template confirmed the separate upload and flash calls. No router firmware code was executed.

Run .\build.ps1 with Python 3.15 and pip. Installing dependencies requires package access or a local cache. Run .venv\Scripts\python -m unittest discover -v for offline tests. The original image test skips when that file is absent. Start source with .venv\Scripts\python app.py. Firmware, analysis files, build logs and generated executables are excluded from Git.

## Support the project

If MyXiaomiRouter helps you manage your network, [star the repository](https://github.com/RafaelTechHub/MyXiaomiRouter) or [report a compatibility issue](https://github.com/RafaelTechHub/MyXiaomiRouter/issues). Include the router model and firmware version. Remove credentials, session tokens and personal network details from screenshots.

<!-- [Buy me a coffee](https://buymeacoffee.com/rafaeltechhub) -->
