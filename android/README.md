# MyXiaomiRouter for Android · 0.4.0 preview

This is a native Android app for Android 8.0 and later. It connects to a Xiaomi router on the same private LAN without a Windows or Raspberry Pi host. The Android preview is separate from the Windows and Pi releases.

## Install

1. [Download the Android preview APK](https://github.com/RafaelTechHub/MyXiaomiRouter/releases/download/android-v0.4.0/MyXiaomiRouter-Android.apk). This preview uses the existing development signing key.
2. Open the APK in the phone's Files app. If Android asks, allow installation for that file manager only. Revoke that permission after installation.
3. Join the router's Wi-Fi, open MyXiaomiRouter and enter the router address and administrator password. The default address is `192.168.31.1`.
4. For HTTPS, compare the SHA-256 fingerprint with a trusted copy before accepting. You can compare it with **Review certificate** in the Windows app for the same router. If the certificate changes, verify it independently before forgetting and re-adding the profile. HTTP requires explicit confirmation and does not encrypt router traffic.

The app stores router addresses, labels, protocol choice, certificate pins and theme locally. Enable **Remember password** to save the router password using Android Keystore encryption. Anyone with access to the unlocked phone can use it. Leave the password blank when signing back in. **Forget password** keeps the profile. Forgetting the router also deletes its saved login. Login tokens stay in memory. Disconnect from **Router** to switch routers. Sign-in is required after activity recreation and after five minutes in the background.

## Features

- **Home** shows a live traffic chart, network map, uptime and configuration checks. Every five seconds the foreground Home screen requests the router's aggregate rates. Use Refresh for other readings.
- **Find routers** asks Wi-Fi gateways to advertise their addresses. Verify the address before entering credentials. You do not need to flash firmware or supply a ROM.
- **Devices** includes a searchable diagram. Select a node to see traffic and assign a nickname stored on this phone for the router IP and client MAC.
- **Internet** offers a speed test, DNS comparison and supported dual WAN policy changes. Per-link tests require load balancing and may temporarily route the phone through each uplink. Adaptive balancing can change weights for everyone. Keep the app open and use Stop and restore before leaving. Force-closing can leave temporary settings behind.
- **Router** shows capabilities and an optional online firmware check. Supported RN02 settings include wireless networks, Ethernet, DHCP and UPnP. Saved Wi-Fi passwords start masked. Screenshots and **Print screen** can include sensitive information.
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
- **⋮** saves a screenshot, saves and shares a PNG, prints or returns to the top. In-app exports mask password fields. Network identifiers can still appear. The eye icon reveals a password on screen. Avoid system screenshots when secrets are visible.
- **Router → WAN setup** handles DHCP, static IPv4, PPPoE, port assignments and device policies. **Failover test** monitors an existing balanced connection and requires manual intervention upstream.
- **Radio settings** reads channel options and detects compatible WPS forms. **System tools** covers router time, schedules, NFC, forced HTTPS and local connection events. **VPN client → Smart VPN** manages domain and device routing in single WAN mode. **Admin access** and **Wi-Fi filter** have separate lists.

### Remaining differences from Windows

See the [screen-by-screen comparison](PARITY.md) for all 27 Windows screens.

Remaining gaps include backup and restore, firmware installation, some advanced WAN settings and Windows-specific host tools. Firmware checks report available versions. Physical phones and live router writes remain unverified.

For the additional Android 15 checks, run the fixture with `--many`, sign in to the emulator host at `10.0.2.2` over HTTP, open Devices and run `python3 tests/emulator_smoke.py --tools` on the emulator host.

### Emulator testing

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
