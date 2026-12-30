# Android 0.30.0 compared with the Windows screens

Each row describes the Android preview's scope. A feature listed here can still be unavailable on a particular model. Writes are limited to RN02 1.0.64. The emulator fixture models a subset of this firmware.

| Windows screen | Android location and current support | Remaining differences |
| --- | --- | --- |
| Overview | Home → Network health → History and diagnostics. Native mwan3 report detection and WAN scores with automatic router status for both links and active-path HTTPS availability, loss, latency and jitter checks on RN02, 24-hour, 7-day and 30-day charts, link events and retention controls | Foreground sampling only. Dual testing temporarily changes phone routing and requires separate verified exits. History stays on the phone |
| Devices | Devices, search, traffic, nicknames and tappable map. Router → Access for internet permissions | Filtered history in System tools |
| Internet | Internet, speed tests and active or dual assessment | Phone-only dual assessment needs load balancing. Full host troubleshooting remains on desktop |
| WAN settings | Internet, WAN1 information and DHCP DNS | Router → WAN setup adds DHCP, static and PPPoE. Advanced networking adds MAC cloning and conditional factory address recovery, link negotiation and IPv6 where supported |
| WAN2 settings | Internet, secondary status and DHCP DNS | Router → WAN setup adds DHCP, static and PPPoE. Advanced networking adds MAC cloning and conditional factory address recovery, link negotiation and IPv6 where supported |
| Multi-WAN | Internet, switch modes and change ratio on an existing dual setup | Router → WAN setup adds enable, disable, port assignment and device policies |
| Adaptive balancing | Internet, foreground two-link comparison and adjustment | Requires keeping the app visible |
| Failover test | Router → Failover test | Start with balancing already enabled |
| DNS benchmark | Internet, current and per-link testing | Phone and Windows host use different network paths |
| Dynamic DNS | Router, profile creation, editing, enable, disable and delete | Service reload included |
| Wireless | Router → Advanced settings, network name, key, security, visibility, power. Router → Wi-Fi QR for guest or saved codes | WPS requires a compatible advertised form |
| Wi-Fi features | Router, supported feature switches | Additional model-specific options |
| Wi-Fi radios | Router → Radio settings, channels, bandwidth and region | Firmware dependent |
| Ethernet ports | Router → Advanced settings | Some firmware-specific assignments |
| DHCP | Router → Advanced settings, pool and DNS controls | LAN IPv4 changes require manual reconnection |
| Reservations | Router → Reservations, add and release | Batch reservation uses current client addresses |
| Services | Router → Advanced settings, UPnP | More service details |
| Access control | Router → Access, client internet permissions | Wi-Fi filter and admin lists added. Lockout safeguards limit changes |
| VPN | Router → VPN client, connect, disconnect, auto-connect and profile management | Smart VPN domain and device lists require single WAN |
| QoS | Router → QoS, bandwidth, per-device and guest limits | Single WAN only, as on Windows |
| Port forwarding | Router, add and remove individual ports and ranges | No bulk editing |
| DMZ | Router, set or disable a DMZ host | Enter an IP directly |
| Management | Router, rename and certificate trust at sign-in | HTTPS-only and NFC switches in System tools. Some controls remain desktop-only |
| System | Router, firmware and uptime | System tools adds zones, scheduled restarts and filtered logs |
| Maintenance | Router → Backup & firmware, verified archive export, selective restore, restart, shutdown and factory reset | Restore needs a trusted archive for this router |
| Firmware | Router → Backup & firmware, local RN02 HDR1 inspection and firmware installation | No third-party plugin installation |
| Cloud updates | Router → Backup & firmware, online check, download, status, cancellation and installation approval | Check progress manually |

Emulator results do not establish real-world ISP, Wi-Fi roaming, hardware performance or provider compatibility.
