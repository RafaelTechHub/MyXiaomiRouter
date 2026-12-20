# RN02 China 1.0.64 screen comparison

The comparison covers the rendered controls and management calls of 12 authenticated pages, plus firmware templates for conditional dialogs. The router was using dual WAN. VPN and QoS controls hidden in that state were compared against templates and tested with simulated data. A mapped screen does not certify that every action works on the device.

| Xiaomi page | English location | Controls reviewed |
|---|---|---|
| home | Overview, Devices, Internet | Interactive mesh map, identity, client search and permission, WAN details, diagnostics, type detection and speed test |
| setting/wifi | Wireless, Wi-Fi features, Wi-Fi radios | Band names, encryption, Wi-Fi 6 compatibility, transmit settings, channel, roaming, TWT, MLO and IoT |
| setting/wan | Internet, WAN settings, WAN2 settings, Ethernet ports | DHCP, static, PPPoE, MTU, DNS, MAC, link speed, IPv6, operating mode, Wi-Fi picker and custom repeater settings |
| setting/safe | Access control, System | Client filtering, management allow list and password |
| setting/lannetset | DHCP, Reservations, Maintenance | /24 and /16 pools, lease, overrides, LAN address, multi-select reservation and removal |
| setting/upgrade | System, Maintenance, Firmware, Cloud updates | Clock, LED, diagnostics, backup, recovery, local image, MPK, reset and online update |
| prosetting/qos | QoS | Bandwidth, device limits and guest allocation when dual WAN is off |
| prosetting/ddns | Dynamic DNS | Provider profiles, update timing and status |
| prosetting/nat | Port forwarding, DMZ, Services | Individual ports, ranges, DMZ and UPnP |
| prosetting/vpn | VPN | Client profiles and Smart VPN domain or MAC routing when dual WAN is off |
| prosetting/upnp | Services | Enable switch and active mapping table |
| prosetting/networkportcustom | Multi-WAN, Ethernet ports | WAN2 port, priority, load ratio, device policies, IPTV, aggregation and gaming |

## Verification boundaries

- Use **Multi-WAN → Check uplinks and DNS** before a change. Configured priority, current uplink and internet reachability are separate observations. Error 6 means the router received no DNS response. It does not identify which downstream or upstream component failed.
- The app skips matching configurations. An existing priority change checks the preferred link, preserves stored line speeds, and omits unchanged port assignments. If the response is lost, the app retries reads only. Actual priority switching and link recovery have not been tested on this network.
- The repeater picker accepts the router’s wireless list or manual entry. The repeater can reuse the upstream settings or broadcast a custom SSID. Tests use simulated network lists and mode changes. After an operating mode change, reconnect to verify the new mode. The router may acquire a different address.
- Overview renders the router’s mesh hierarchy using native selectable cards. Tests cover nested links, branch folding, unavailable maps and client counts. A secondary node opens a separate sign-in after confirmation. Live mesh hardware and mode transitions remain unverified. Mobile app downloads and promotional QR links are excluded. The MPK installer compares file hashes before upload and relies on the router's acceptance response. Use trusted Xiaomi packages only.
- Live effects of configuration writes, external services, package installation and mode-dependent controls remain unverified. No claim of complete parity.
