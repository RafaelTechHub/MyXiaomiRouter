# MyXiaomiRouter for Android · 0.1.0 preview

This is a native Android app for Android 8.0 and later. It connects to a Xiaomi router on the same private LAN without a Windows or Raspberry Pi host. The Android preview is separate from the Windows and Pi releases.

## Install

1. Transfer `dist/MyXiaomiRouter-Android.apk` from the Windows project folder to the phone over USB. This is a locally signed development build.
2. Open the APK in the phone's Files app. If Android asks, allow installation for that file manager only. Revoke that permission after installation.
3. Join the router's Wi-Fi, open MyXiaomiRouter and enter the router address and administrator password. The default address is `192.168.31.1`.
4. For HTTPS, compare the SHA-256 fingerprint with a trusted copy before accepting. You can compare it with **Review certificate** in the Windows app for the same router. If the certificate changes, verify it independently before forgetting and re-adding the profile. HTTP requires explicit confirmation and does not encrypt router traffic.

The app stores router addresses, labels, protocol choice, certificate pins and theme locally. It does not save passwords or login tokens to disk. Disconnect from **Router** to switch routers. Sign-in is required after activity recreation and after five minutes in the background.

## Features

- **Home** shows a live traffic chart, network map, uptime and configuration checks. Every five seconds the foreground Home screen requests the router's aggregate rates. Use Refresh for other readings.
- **Devices** lists connected clients by recent throughput. Search by name, IP or MAC and tap a client for details.
- **Internet** shows WAN roles, DHCP, gateway, DNS and Wi-Fi information when available. The optional four-connection speed test runs from the phone to Cloudflare and can transfer up to 100 MB. Mobile data or a VPN can affect the result.
- **Router** supports confirmed router renaming with read-back verification on RN02 firmware 1.0.64. All other configuration is read-only. Other models need a compatible sign-in page.

Use the existing Windows or LAN version for advanced changes such as WAN policies, firmware installation and Wi-Fi configuration. The preview has been compiled, signature-checked and tested with a simulated router. Real Android hardware and live router writes remain untested.

## Development

Android Studio is optional. Open this directory in Android Studio to use the Gradle project. Alternatively use a Linux shell with JDK 21, Android SDK platform 35, build tools 35.0.0, zip and ANDROID_HOME configured.

```sh
sh test.sh
sh build-apk.sh
```

The JVM fixture tests fetch a checksum-verified JSON library for testing. The application itself uses Android's JSON library. The shell build produces `out/MyXiaomiRouter-Android.apk` with the development key in `$HOME/.android/debug.keystore`. Keep that key to install subsequent builds over this preview. The local Podman build uses the `mxr-android-dev` volume for this purpose. Use a dedicated release key for public distribution.
