"""Exercise a dedicated emulator already signed into emulator_router.py only."""
import re
import sys
import subprocess
import time
import xml.etree.ElementTree as ET


def shell(cmd):
    return subprocess.check_output(["adb", "-e", "shell", cmd], timeout=20).decode()


def screen():
    raw = shell("uiautomator dump /sdcard/mxr-tests.xml >/dev/null && cat /sdcard/mxr-tests.xml")
    return [(n.get("text"), list(map(int, re.findall(r"\d+", n.get("bounds")))), n.get("class"))
            for n in ET.fromstring(raw).iter("node") if n.get("text")]


def locate(text, scroll=False, edit=False):
    for attempt in range(7):
        rows = screen()
        for label, (x,y,r,b), kind in reversed(rows):
            if (label==text or label.startswith(text+" · ")) and b-y>(2 if text=="Node 31" else 17) and (not edit or kind.endswith("EditText")):
                return (x+r)//2, (y+b)//2
        if attempt==6 or not scroll and attempt>=2:
            raise AssertionError((text, [t[0] for t in rows]))
        if scroll:
            shell("input swipe 239 473 239 276 380")
        else:
            time.sleep(.4)


def tap(text, scroll=False):
    shell("input tap %d %d" % locate(text,scroll))
    time.sleep(.4)


def fill(label,value):
    x,y=locate(label,True,True)
    shell(f"input tap {x} {y}; input text {value}; input keyevent 4")
    time.sleep(.4)


def confirm():
    tap("CONTINUE")
    locate("Ready")


def menu():
    tap("Router")
    locate("Network services")


def reservations():
    tap("Reservations")
    tap("Choose client",True)
    tap("Tablet")
    tap("Review reservation",True)
    confirm()
    tap("Remove 192.168.31.20")
    confirm()
    locate("No reserved addresses.")
    print("Reservation add and release passed",flush=True)


def access():
    tap("Access")
    tap("Block internet")
    confirm()
    tap("Allow internet")
    confirm()
    locate("Block internet")
    print("Client access block and restore passed",flush=True)


def dmz():
    tap("DMZ")
    fill("LAN host","192.168.31.20")
    tap("Review DMZ",True)
    confirm()
    tap("Disable DMZ")
    confirm()
    locate("Disabled")
    print("DMZ enable and disable passed",flush=True)


def forwarding():
    tap("Port forwarding")
    fill("Rule name","Printer")
    fill("LAN address","192.168.31.20")
    fill("External port","8000")
    tap("Review forwarding",True)
    confirm()
    locate("Remove rule")
    tap("Remove rule")
    confirm()
    locate("Add a forwarding rule")
    print("Port forwarding add and remove passed",flush=True)


if __name__=="__main__":
    assert shell("getprop ro.kernel.qemu").strip()=="1"
    assert any(text.startswith("10.0.2.2   /   HTTP") for text,_,_ in screen()), "Use only the loopback fixture"
    if "--batch" in sys.argv:
        menu()
        tap("Reservations")
        tap("Reserve multiple devices", True)
        for device in ("Tablet","Phone"):
            tap(device)
        tap("REVIEW")
        confirm()
        locate("Remove 192.168.31.20", True)
        locate("Remove 192.168.31.21", True)
        print("Bulk reservation readback passed",flush=True)
        sys.exit()
    if "--network" in sys.argv:
        menu()
        tap("Advanced networking")
        tap("WAN1")
        target="02:00:00:00:00:99"
        if any(t==target for t,_,_ in screen()):
            target="02:00:00:00:00:98"
        fill("New MAC address",target)
        tap("Clone MAC", True)
        confirm()
        locate(target,True)
        print("MAC clone readback passed",flush=True)
        menu()
        tap("Backup & firmware")
        for action in ("Restart","Shut down","Factory reset"):
            tap(action,True)
            tap("CONTINUE")
            if action=="Factory reset":
                locate("Erase all router settings?")
                fill("Type RESET","RESET")
                tap("ERASE")
            locate(action+" requested.")
            if action!="Factory reset":
                tap("Connect",True)
                tap("CONTINUE")
                print("Unlock the emulator using its Android screen lock",flush=True)
                for _ in range(20):
                    if any(t=="Lab router" for t,_,_ in screen()):
                        break
                    time.sleep(.5)
                else:
                    raise AssertionError("Fixture dashboard not reached")
                menu()
                tap("Backup & firmware")
        print("Simulated power actions passed",flush=True)
        sys.exit()
    if "--tools" in sys.argv:
        tap("Devices")
        locate("12 devices")
        tap("+")
        tap("⊡")
        tap("Node 31")
        locate("Node 31")
        shell("input keyevent 4")
        print("12-node map, zoom, fit and details passed",flush=True)
        for section,action,expected in [
            ("Wi-Fi filter","Use allow list","Wi-Fi allow list"),
            ("Wi-Fi filter","Use block list","Wi-Fi block list"),
            ("Admin access",None,"Admin access · On"),
            ("WAN setup","Edit WAN1","DHCP"),
            ("Radio settings","Check WPS support","Start WPS pairing"),
            ("System tools","View clock & choose time zone","Router time"),
            ("Failover test",None,"Guided failover test")]:
            menu()
            tap(section,True)
            if action:
                tap(action,True)
            if section=="Wi-Fi filter":
                confirm()
            locate(expected,True)
            if section=="System tools":
                shell("input keyevent 4")
            print(section,"passed",flush=True)
        sys.exit()
    if "--vpn" in sys.argv:
        menu()
        tap("VPN client",True)
        tap("Smart VPN")
        tap("Switch to Domain")
        confirm()
        fill("Domain","example.org")
        tap("Add VPN rule",True)
        confirm()
        tap("Remove example.org",True)
        confirm()
        tap("Switch to Off",True)
        confirm()
        locate("Smart VPN · Off")
        print("Smart VPN mode and domain rules passed",flush=True)
        sys.exit()
    if "--single" in sys.argv:
        menu()
        tap("QoS",True)
        tap("Enable QoS", True)
        confirm()
        tap("Disable QoS", True)
        confirm()
        locate("Quality of service · Off")
        print("QoS enable and restore passed", flush=True)
        menu()
        tap("VPN client",True)
        tap("Connect VPN", True)
        confirm()
        tap("Disconnect VPN", True)
        confirm()
        locate("Router VPN · Disconnected")
        print("VPN connect and disconnect passed", flush=True)
        sys.exit()
    for test in (dmz,forwarding,reservations,access):
        menu()
        test()
    menu()
    tap("Wi-Fi QR",True)
    tap("Show QR")
    tap("CONTINUE")
    tap("HIDE")
    print("QR dialog opened and closed", flush=True)
    menu()
    tap("Dynamic DNS",True)
    tap("New profile", True)
    locate("Provider")
    print("DDNS editor opened", flush=True)
    menu()
    tap("QoS",True)
    locate("QoS is unavailable in dual WAN mode.")
    tap("VPN client",True)
    locate("Router VPN requires single WAN.")
    print("Dual WAN restrictions passed", flush=True)
