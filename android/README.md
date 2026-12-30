# MyXiaomiRouter for Android · 0.30.0 preview

**Device access from the map** · On the validated RN02 firmware, select a connected client on the diagram. On Android, tap **Device access**. **Block internet** applies the router’s MAC-based WAN permission and leaves LAN access available. Select **Allow internet** to reverse it. **Block Wi-Fi** appears for wireless clients when the router’s Wi-Fi blocklist is already active. This may disconnect the device immediately. Remove its MAC under **Access control** or **Router → Wi-Fi filter** on Android. The map never enables filtering or switches list modes. Protected clients, access points and the management device are excluded. Randomized MAC addresses can change which rules apply. These controls do not filter individual ports or websites.


**Visual controls · v1.0.23** — The LAN and Pi dashboards use icon shortcuts and relative download and upload bars. The longer bar indicates the higher current rate. Open Traffic for history. Android keeps four labeled tabs and uses icons for theme, refresh and screen controls. Long-press a toolbar action for its label. The icons are bundled for offline use.


**Xiaomi and Redmi sign-in** · Enter the router's LAN address and its local administrator password. Leave the username as **admin** for a password-only MiWiFi page. Change it only if your device uses another local account. The app recognizes SHA-256 and older SHA-1 MiWiFi challenges with supported page metadata. Unknown methods stop before credentials are submitted. ISP-specific portals, cloud-only login and other authentication protocols may be incompatible. Other firmware uses per-setting checks. AX3000 and Redmi hardware require live verification.

**Detected settings** · On other compatible firmware, open Overview in Windows or the LAN/Pi settings dashboard, or Router details on Android. The app checks the authenticated web interface for a known save action and reads the current value. It can offer router name, status LED, target wake time, automatic channel adjustment, multi-link operation, Xiaomi IoT relay and UPnP. Discovery sends no changes. Review one change at a time. The app rechecks the firmware and previous value before saving and reads back the result. A listed action can still be rejected by firmware. If verification fails, refresh before retrying. Refresh to detect changes after a firmware update.

**Compatible network settings in v1.0.23** · On Windows, LAN and Pi, look under Wireless, Internet and DHCP. On Android, open Router → Advanced settings. The app matches local management actions to supported response formats, independently for each page.

| Area | When detected |
|---|---|
| Two Wi-Fi radios | Edit names, keys, security, visibility and transmit power. Keep existing band steering and channels. |
| Primary WAN | Configure DHCP DNS, PPPoE credentials and MTU, or static IPv4 and gateway. Modes depend on the router page and current settings. Use HTTPS to protect ISP credentials. |
| Active dual WAN | Change load balancing capacities or prefer either WAN with failover. Keep existing port assignments. Both uplinks must be readable and target links must pass router diagnostics. Set up the ports in Xiaomi’s interface on unverified firmware. |
| Active /24 or /16 DHCP server | Change the pool, lease time, DNS and gateway. Disabling DHCP is unavailable on unverified firmware. |
| Firmware | See detected update checks, status when available and upload support. Online checks require approval. For other models, stage the official update in Xiaomi’s interface and refresh. Installation approval appears only when the router exposes the permission action and reports a staged, newer release matching its hardware. Local image flashing still requires a validated profile. Reconnect after reboot and verify the installed version. |

AX3000 compatibility was tested using simulated responses. Regional revisions, ISP firmware and Redmi models may expose different actions. Missing or incompatible forms remain unavailable. No firmware binary is required for discovery.

**Printers on demand** · Open Devices → Printers. Only **Refresh printers** starts discovery and reads supply levels. The dashboard retains the last results during the session. Reopening it or refreshing router data does not poll printers. Select a printer's controls or choose **Enter printer IP** for an IPP queue check. A test page requires explicit confirmation. No printer scheduler, background notifications or boot permissions are used. Battery Saver also slows visible Home traffic updates from five to twenty seconds.

**Network map** — Open Connected devices (Devices on Android) to see all clients together. Select a node for details or filter by connection. Icons suggest device types from names and fall back to the connection type when a name is unfamiliar. Use the MAC address to confirm identity.

This is a native Android app for Android 8.0 and later. It connects to a Xiaomi router on the same private LAN without a Windows or Raspberry Pi host. The Android preview is separate from the Windows and Pi releases.

## Install

1. [Download Android 0.30.0](https://github.com/RafaelTechHub/MyXiaomiRouter/releases/download/v1.1.3/MyXiaomiRouter-Android.apk). This preview uses the same development signing key as 0.5.0.
2. Open the APK in the phone's Files app. If Android asks, allow installation for that file manager only. Revoke that permission after installation.
3. Join the router's Wi-Fi, open MyXiaomiRouter and enter the router address and administrator password. The default address is `192.168.31.1`.
4. For HTTPS, compare the SHA-256 fingerprint with a trusted copy before accepting. You can compare it with **Review certificate** in the Windows app for the same router. If the certificate changes, verify it independently before forgetting and re-adding the profile. HTTP requires explicit confirmation and does not encrypt router traffic.

### Unlock a saved login

1. Set a secure lock in Android Settings. Choose **Pattern** if you prefer drawing a pattern. Android uses your existing screen lock, so a PIN or password works too.
2. Enter the router password, turn on **Remember password**, tap **Connect** and confirm the system unlock prompt.
3. On later visits, leave the password blank and connect. Complete Android’s screen-lock prompt each time. Cancelling stops sign-in. You can sign in manually without saving if no lock is configured.

Android verifies the screen lock. MyXiaomiRouter does not receive or store your pattern. The Android 11+ prompt uses the platform biometric API with only the device credential enabled. The app does not request fingerprint or face recognition. Android 8–10 use the system credential confirmation screen.

Saved passwords are encrypted with Android Keystore. Older entries are re-encrypted on their first successful saved sign-in. Removing or resetting your device lock can make stored passwords unreadable. Enter your router password again to save a replacement. **Forget password** deletes the saved login and retains the profile. Router login tokens stay in memory. Sign out under **Router** before handing the phone to someone else. The prompt protects saved sign-ins, not an already open dashboard.

## Features

- **Home** shows a live traffic chart, network map, uptime and configuration checks. Every five seconds the foreground Home screen requests the router's aggregate rates. Use Refresh for other readings.
- **Find routers** asks Wi-Fi gateways to advertise their addresses. Verify the address before entering credentials. You do not need to flash firmware or supply a ROM.
- **Devices** includes a searchable diagram. Select a node to see traffic and assign a nickname stored on this phone for the router IP and client MAC.
- **Internet** offers a speed test, DNS comparison and supported dual WAN policy changes. Per-link tests require load balancing and may temporarily route the phone through each uplink. Adaptive balancing can change weights for everyone. Keep the app open and use Stop and restore before leaving. Force-closing can leave temporary settings behind.
- **Router** shows capabilities and an optional online firmware check. Supported RN02 settings include wireless networks, Ethernet, DHCP and UPnP. Saved Wi-Fi passwords start masked. Screenshots and **Print screen** can include sensitive information.

### Network health

**Native WAN monitoring** automatically reads existing mwan3 interface reports in normal status responses. Fresh loss, latency and jitter can supply the score on each supported link. Partial reports show available values and retain fallback checks. No tracker activation, router changes or background services are required. The BE6500 with firmware 1.0.64 did not expose these metrics in physical testing. See the [measurement sources](../README.md#native-wan-monitoring).

Open **Home → Network health → History and diagnostics** for 24-hour, 7-day and 30-day views. Android samples the router on sign-in, on refresh and about once a minute while signed in and visible. Active tasks can delay a sample. Monitoring stops when the app leaves the foreground. On the supported BE6500, automatic quality checks run about every four minutes while Home is visible on verified Wi-Fi and Battery Saver is off. The router reports availability for both WANs. The phone checks the active exit with ipify and sends five pings each to Google, Cloudflare and the router. No automatic test switches routes or creates device rules. During load balancing only the router status is available automatically. Tap **Pause automatic checks** to stop external checks without disabling local history.

The baseline score describes IPv4 readiness. A connected link earns 40 points, an IPv4 address adds 35, a gateway adds 10 and IPv4 DNS adds 15. A reported disconnection scores zero. Dual WAN uses the mean of both links. An unknown link leaves the combined score unavailable. Even a score of 100 cannot confirm internet access. Check recommendations against your router, especially when firmware omits fields.

On the validated BE6500 profile, **Test active WAN** checks the active path during single-WAN or failover operation without changing the router. **Test both WANs** temporarily routes only the phone through one WAN at a time, including when failover is configured. This requires explicit confirmation and can briefly disrupt the phone. Keep the app open during cleanup. If the router cannot apply the policy, the phone already has a rule, or ipify reports the same IPv4 exit on both paths, the app discards the comparison. Check device policies if cleanup cannot be verified.

Android uses HTTPS to ipify for availability and exit verification. The phone pings Google, Cloudflare and the router. The two public targets contribute equally to loss, median latency and jitter (mean absolute change between successive replies). Loss on the local router check prevents attributing the result to an ISP. Two Xiaomi diagnostics reporting a WAN outage (5, 10 or 19) score zero and are identified as router reports. A failed HTTPS check alone does not establish an outage.

Verified results adjust readiness scores for up to five minutes. Deduct 5 points per percentage point of loss (up to 50), 1 point per 4 ms of latency over 40 ms (up to 25), and 1 point per ms of jitter over 5 ms (up to 25). A measured reachable link scores at least 1. Insufficient public replies leave the measured score unavailable. The dashboard also accepts idle measurements from a verified dual-WAN performance assessment. Untested links show readiness only. Tests that change routing require confirmation.

Each chart groups observations into 24 equal intervals. Gray ticks indicate no score. The timeline lists up to ten observed link losses and recoveries. Gaps do not prove an outage. This phone keeps the router address, timestamps and WAN scores in local SQLite storage. Choose **Keep history** to retain 1, 7, 30 (default) or 90 days for all routers. A shorter period deletes older samples after confirmation.

### Network services

Open **Router → Network services** on a validated RN02. Tap **All network services** to return to the list. Review the confirmation before applying changes. If verification fails, reload the section before retrying.

| Section | Controls |
| --- | --- |
| Reservations | Assign a LAN address to a known client, check conflicts and release a reservation. |
| Access | Allow or block internet for eligible clients. The current phone, protected clients and access points are excluded. |
| Port forwarding | Create or remove TCP, UDP or combined rules for individual ports and ranges. |
| DMZ | Review, enable or disable exposure of one LAN address. This can expose services to the internet. |
| Dynamic DNS | Add, edit, enable, disable or remove a profile. WAN2 supports IPv4 only. |
| QoS | In single WAN mode, set line rates in Mbps, device limits in KB/s and guest shares in percent. |
| VPN client | Manage router-side PPTP and L2TP profiles in single WAN mode. |
| Wi-Fi QR | Show a code for an existing network or enter guest credentials manually. Anyone who sees the code can read the password. |

Use HTTPS to protect credentials in transit. QR codes are generated locally with ZXing Core 3.5.3 (Apache 2.0, license included in the APK).

### Android controls

- **Devices** opens a single map of every returned device. Filter by connection, zoom with + and −, drag while zoomed, or use the square to fit all. Tap a node to view details or give it a local name.
- **⋮** saves a screenshot, saves and shares a PNG or returns to the top. In-app exports mask password fields. Network identifiers can still appear. The eye icon reveals a password on screen. Avoid system screenshots when secrets are visible.
- **Router → WAN setup** handles DHCP, static IPv4, PPPoE, port assignments and device policies. **Failover test** monitors an existing balanced connection and requires manual intervention upstream.
- **Radio settings** reads channel options and detects compatible WPS forms. **System tools** covers router time, schedules, NFC, forced HTTPS and local connection events. **VPN client → Smart VPN** manages domain and device routing in single WAN mode. **Admin access** and **Wi-Fi filter** have separate lists.

### Address management

- In **Router → Reservations → Reserve multiple devices**, select connected clients and review their current IPs. The app checks for conflicts and reads back every saved entry.
- **Router → Advanced networking → LAN IPv4 address** supports private /24 networks and eligible /16 networks. The app checks for overlap with WAN subnets. Changing the LAN may disconnect every device. Reconnect to the new address to verify it.
- In **Advanced networking**, open WAN1 or WAN2. **Use factory MAC** appears when the firmware supplies a different original address. It fills the input. Review and confirm **Clone MAC** separately to save.

### Router maintenance

Open **Router → Backup & firmware** on RN02 1.0.64. Keep the app open during transfers. Prefer a verified HTTPS connection. An HTTP connection can expose settings and credentials.

1. **Create backup** writes a gzip archive to the location you choose and reads it back for a byte-for-byte comparison. Use private storage. A failed export can leave an empty or incomplete file.
2. **Review backup** sends a trusted archive from this router (up to 16 MiB) to the router. Check only the sections you intend to replace. The app checks the archive again before restoring. Avoid concurrent administration. You may need the old Wi-Fi or admin password afterward.
3. **Inspect firmware** reads a local RN02 release image up to 128 MiB. Verify the displayed SHA-256 against a trusted source. The app checks layout, model, version and file consistency but cannot establish publisher authenticity. It blocks older versions. Approve installation only after backing up.
4. **Check online** asks the router for an update. Use **Update status** to refresh download progress, stop a download or approve installation. Only approve a download you initiated.
5. Leave power connected throughout installation. After reboot, reconnect and check firmware and settings. An accepted request does not guarantee successful installation. If a transfer times out, check router state before trying again. Unrecognized firmware uses per-setting checks.

**Router → Advanced networking** includes MAC cloning, Ethernet negotiation, IPv6 firewall, WAN IPv6 modes and LAN client addressing. Keep a record of existing values. A change can interrupt access.

### Remaining differences from Windows

See the [screen-by-screen comparison](PARITY.md) for all 27 Windows screens.

Windows-specific host tools remain unavailable on Android. Physical phones and live router writes remain unverified.

For the additional Android 15 checks, run the fixture with `--many`, sign in to the emulator host at `10.0.2.2` over HTTP, open Devices and run `python3 tests/emulator_smoke.py --tools` on the emulator host.

### Emulator testing

For reservation testing, start the fixture with `--batch`, sign in to the emulator fixture, open Devices and run `python3 tests/emulator_smoke.py --batch`. For saved sign-in testing, set a pattern on a disposable emulator, save a dummy login and restart the app. Cancel the unlock dialog and verify the fixture login count stays unchanged. Repeat with the correct pattern and verify the dashboard opens.

For maintenance testing, launch the isolated fixture with `--maintenance`. The synthetic cloud update and power endpoints only record requests. Sign in with a dummy remembered password at `10.0.2.2` over HTTP, select Devices and run `python3 tests/emulator_smoke.py --network` from the emulator host. Use a dedicated emulator with no real router credentials. The script checks MAC readback and the restart, shutdown and factory-reset confirmation paths.

To test file handling manually in this fixture, create a backup in Downloads, open it again and restore only LAN and DHCP. The fixture logs the selected section. Copy a known RN02 release to emulator storage, inspect the file, and compare its SHA-256 with the local original and the simulated upload log. The fixture records the install request without flashing hardware. No ROM is distributed in this repository.


The Android 15 x86_64 smoke tests use an isolated emulator and the loopback-only fixture in `tests/emulator_router.py`. It has synthetic data and no real authentication. Use dummy credentials only. From the signed-in Home screen, run `python3 tests/emulator_smoke.py` on the emulator host with adb available. The script checks the emulator and fixture address before exercising controls. Restart the fixture between runs. To exercise the single-WAN QoS and VPN flows, start the fixture with --single, sign in again, then run the smoke script with --single.

## WAN performance assessment

Under Internet, assess the active WAN with no configuration changes, or use Compare WAN1 and WAN2 when load balancing is already enabled. Comparison temporarily routes the phone through each link and checks distinct public exits via ipify. Keep the phone awake and the app open until cleanup is verified. The test uses up to 515 MB of Cloudflare data per WAN. It compares one request with four parallel transfers, pings Google, Cloudflare and the local gateway, and reports latency, jitter, missed replies and median delay increases under load. Android ping support varies. Compare with a wired host to separate Wi-Fi effects.

## Development

Android Studio is optional. Open this directory in Android Studio to use the Gradle project. Alternatively use a Linux shell with JDK 21, Android SDK platform 35, build tools 35.0.0, zip and ANDROID_HOME configured.

```sh
sh test.sh
sh build-apk.sh
```

The JVM fixture tests fetch a checksum-verified JSON library for testing. The application itself uses Android's JSON library. The shell build produces `out/MyXiaomiRouter-Android.apk` with the development key in `$HOME/.android/debug.keystore`. Keep that key to install subsequent builds over this preview. The local Podman build uses the `mxr-android-dev` volume for this purpose. Use a dedicated release key for public distribution.

## Sync names on your LAN

In the signed-in LAN or Pi dashboard, open **Name sync** and create a private sync code. On Android, sign in to the same router address, open **Router → Name sync**, select **Scan QR code** and confirm the hub address, or paste the code. Keep it private. It allows ongoing access to WAN names, device nicknames and associated MAC addresses. The hub wins initial conflicts. Later edits sync while the app is open, including resets. Offline edits retry on reconnect. No background task runs while the app is closed.
