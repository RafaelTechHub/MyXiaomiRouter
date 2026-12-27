# MyXiaomiRouter for Android · 0.2.0 preview

This is a native Android app for Android 8.0 and later. It connects to a Xiaomi router on the same private LAN without a Windows or Raspberry Pi host. The Android preview is separate from the Windows and Pi releases.

## Install

1. Download the [Android APK](https://github.com/RafaelTechHub/MyXiaomiRouter/releases/download/v1.0.10/MyXiaomiRouter-Android.apk) on your phone. This is a locally signed development build.
2. Open the APK in the phone's Files app. If Android asks, allow installation for that file manager only. Revoke that permission after installation.
3. Join the router's Wi-Fi, open MyXiaomiRouter and enter the router address and administrator password. The default address is `192.168.31.1`.
4. For HTTPS, compare the SHA-256 fingerprint with a trusted copy before accepting. You can compare it with **Review certificate** in the Windows app for the same router. If the certificate changes, verify it independently before forgetting and re-adding the profile. HTTP requires explicit confirmation and does not encrypt router traffic.

The app stores router addresses, labels, protocol choice, certificate pins and theme locally. It does not save passwords or login tokens to disk. Disconnect from **Router** to switch routers. Sign-in is required after activity recreation and after five minutes in the background.

## Features

- **Home** shows a live traffic chart, network map, uptime and configuration checks. Every five seconds the foreground Home screen requests the router's aggregate rates. Use Refresh for other readings.
- **Find routers** asks Wi-Fi gateways to advertise their addresses. Verify the address before entering credentials. You do not need to flash firmware or supply a ROM.
- **Devices** includes a searchable diagram. Select a node to see traffic and assign a nickname stored on this phone for the router IP and client MAC.
- **Internet** offers a speed test, DNS comparison and supported dual WAN policy changes. Per-link tests require load balancing and may temporarily route the phone through each uplink. Adaptive balancing can change weights for everyone. Keep the app open and use Stop and restore before leaving. Force-closing can leave temporary settings behind.
- **Router** shows capabilities and an optional online firmware check. Supported RN02 settings include wireless networks, Ethernet, DHCP and UPnP. Saved Wi-Fi passwords start masked. Screenshots and **Print screen** can include sensitive information.
- This preview does not yet include every desktop workflow. Use Windows or LAN for firmware installation, Wi-Fi pairing codes and advanced services such as VPN. Testing used simulated router replies. Phone hardware and live writes remain unverified.

## WAN performance assessment

Under Internet, assess the active WAN with no configuration changes, or use Compare WAN1 and WAN2 when load balancing is already enabled. Comparison temporarily routes the phone through each link and checks distinct public exits via ipify. Keep the phone awake and the app open until cleanup is verified. The test uses up to 515 MB of Cloudflare data per WAN. It compares one request with four parallel transfers, pings Google, Cloudflare and the local gateway, and reports latency, jitter, missed replies and median delay increases under load. Android ping support varies. Compare with a wired host to separate Wi-Fi effects.

## Development

Android Studio is optional. Open this directory in Android Studio to use the Gradle project. Alternatively use a Linux shell with JDK 21, Android SDK platform 35, build tools 35.0.0, zip and ANDROID_HOME configured.

```sh
sh test.sh
sh build-apk.sh
```

The JVM fixture tests fetch a checksum-verified JSON library for testing. The application itself uses Android's JSON library. The shell build produces `out/MyXiaomiRouter-Android.apk` with the development key in `$HOME/.android/debug.keystore`. Keep that key to install subsequent builds over this preview. The local Podman build uses the `mxr-android-dev` volume for this purpose. Use a dedicated release key for public distribution.
