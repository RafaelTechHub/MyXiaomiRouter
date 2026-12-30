import hashlib, ipaddress, re, secrets, time
import requests
import threading
import sys

if sys.platform == "win32":
    import win32cred
    import win32timezone  # noqa: F401 - CredRead dynamically imports this to decode LastWritten.
import ssl, os
from pathlib import Path


def address(value):
    ip = ipaddress.IPv4Address(value.strip())
    if not any(
        ip in ipaddress.ip_network(n)
        for n in ("192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12")
    ):
        raise ValueError("Enter a private LAN IPv4 address.")
    return str(ip)


class UnsupportedLogin(RuntimeError):
    def __init__(self):
        super().__init__(
            "This page does not advertise a supported Xiaomi or Redmi MiWiFi login. "
            "Check the router address and finish setup in its local interface. No password was sent."
        )


DEVICE = r"""\bdeviceId['"]?\s*[:=]\s*['"]((?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2})['"]"""
LOGIN_KEY = r"""\bEncrypt['"]?\s*[:=]\s*\{[^{}]{0,1024}?\bkey['"]?\s*:\s*['"]([0-9a-fA-F]{32})['"]"""
MODE = r"""\bnewEncryptMode['"]?\s*(?:=(?!=)|:)\s*"""
MODE_VALUE = r"""(?:parseInt\s*\(\s*)?['"]?([01])['"]?(?=\s*[,;)}\r\n]|\s*$)"""


def login_info(page, init):
    device = re.search(DEVICE, page, re.I)
    key = re.search(LOGIN_KEY, page)
    if not device or not key:
        raise UnsupportedLogin()
    modes = list(re.finditer(MODE, page))
    parsed = (re.match(MODE_VALUE, page[m.end() :]) for m in modes)
    values = {match[1] if match else None for match in parsed}
    if modes:
        if len(values) != 1 or None in values:
            raise UnsupportedLogin()
        mode = values.pop()
    else:
        try:
            info = init()
        except RuntimeError:
            info = {}
        mode = str(info.get("newEncryptMode", ""))
        if (
            not mode
            and re.search(r"\b(?:CryptoJS\.SHA1|Sha1\.hash)\s*\(", page)
            and not re.search("sha256", page, re.I)
        ):
            mode = "0"
    if mode not in ("0", "1"):
        raise UnsupportedLogin()
    return device[1], key[1], mode


def account(value):
    name = value.strip() or "admin"
    if len(name) > 64 or not name.isprintable():
        raise ValueError("Use a router username of up to 64 printable characters.")
    return name


def vault(host, password=None, username="admin"):
    name = account(username)
    suffix = "" if name == "admin" else "/" + hashlib.sha256(name.encode()).hexdigest()
    return _credential("MyXiaomiRouter/" + address(host) + suffix, password)


def _credential(key, password=None):
    if sys.platform != "win32":
        raise RuntimeError("Credential Manager requires Windows.")
    try:
        if password is None:
            blob = win32cred.CredRead(key, 1)["CredentialBlob"]
            return (
                blob if isinstance(blob, str) else bytes(blob).decode("utf-16-le")
            ).rstrip("\0")
        if password:
            win32cred.CredWrite(
                dict(
                    Type=1,
                    TargetName=key,
                    UserName="admin",
                    CredentialBlob=password,
                    Persist=2,
                ),
                0,
            )
        else:
            win32cred.CredDelete(key, 1)
    except Exception as e:
        code = getattr(e, "winerror", None)
        if code != 1168 or password:
            action = "read" if password is None else "save" if password else "remove"
            detail = f"Windows error {code}" if code else type(e).__name__
            raise RuntimeError(
                f"Could not {action} the saved login ({detail})."
            ) from None
        return ""
    if password:
        try:
            verified = _credential(key) == password
        except RuntimeError:
            verified = False
        if not verified:
            raise RuntimeError(
                "Windows accepted the saved login but the app could not verify it. "
                "Try signing in again before replacing it."
            )


def credential_self_test():
    # Keep test entries separate from every address used by the application.
    key = "MyXiaomiRouter-SelfTest/" + secrets.token_hex(16)
    value = secrets.token_hex(12) + "Ü测试"
    try:
        _credential(key, value)
        if _credential(key) != value:
            raise RuntimeError("Credential read-back failed.")
    finally:
        _credential(key, "")
    if _credential(key):
        raise RuntimeError("Temporary credential cleanup failed.")


def pin_path(host):
    return (
        Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share")
        / "MyXiaomiRouter"
        / (address(host) + ".sha256")
    )


def fingerprint(pem):
    return hashlib.sha256(ssl.PEM_cert_to_DER_cert(pem)).hexdigest()


def certificate(host):
    try:
        return ssl.get_server_certificate((address(host), 443), timeout=5)
    except OSError:
        raise RuntimeError("Cannot read the router certificate on port 443.") from None


def trust(host, pem):
    file = pin_path(host)
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(fingerprint(pem), encoding="ascii")


class RouterTLS(requests.adapters.HTTPAdapter):
    def __init__(self, pem, expected):
        if fingerprint(pem) != expected:
            raise RuntimeError(
                "Router certificate changed. Verify the new fingerprint before reconnecting."
            )
        self.pem, self.expected = pem, expected
        super().__init__()

    def init_poolmanager(self, *args, **kwargs):
        ctx = ssl.create_default_context(cadata=self.pem)
        ctx.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
        super().init_poolmanager(
            *args, ssl_context=ctx, assert_fingerprint=self.expected, **kwargs
        )


class Router:
    def __init__(self, host, https=False):
        self.host = address(host)
        self.https = https
        self.origin = ("https://" if https else "http://") + self.host
        self.base = self.origin + "/cgi-bin/luci"
        self._request_lock = threading.RLock()
        self.session = requests.Session()
        self.session.trust_env = False
        self.prefix = None
        if https:
            file = pin_path(self.host)
            if not file.exists():
                raise RuntimeError("Review the HTTPS certificate before connecting.")
            self.session.mount(
                "https://",
                RouterTLS(
                    certificate(self.host), file.read_text(encoding="ascii").strip()
                ),
            )

    def request(self, path, data=None, html=False):
        # Serialize session access with the signed-in health sampler.
        with self._request_lock:
            return self._request(path, data, html)

    def _request(self, path, data=None, html=False):
        try:
            r = self.session.request(
                "GET" if data is None else "POST",
                self.base + path,
                data=data,
                timeout=(
                    4,
                    60
                    if path.endswith(
                        (
                            "wifi_list",
                            "nettb2",
                            "bandwidth_test",
                            "scan_mesh_node",
                            "set_all_wifi",
                            "set_ps_service",
                            "sys_log",
                            "upload_log",
                            "check_rom_update",
                        )
                    )
                    else 10,
                ),
                allow_redirects=False,
            )
            if not self.https and r.status_code in (301, 302, 307, 308):
                raise RuntimeError(
                    "The router redirected this request. Review its certificate and choose HTTPS."
                )
            if r.status_code != 200:
                raise RuntimeError(
                    f"HTTP {r.status_code}. Check the router address or sign in again."
                )
            if html:
                return r.content.decode("utf8", "replace")
            obj = r.json()
        except requests.JSONDecodeError:
            raise RuntimeError("Unexpected reply. Sign in again.") from None
        except requests.exceptions.SSLError:
            raise RuntimeError(
                "The HTTPS certificate could not be verified. No HTTP fallback was attempted."
            ) from None
        except requests.RequestException:
            raise RuntimeError(
                "Router unreachable. Check your LAN connection and refresh before retrying."
            ) from None
        # Xiaomi uses the code itself as the state on this one read.
        if (
            self.prefix
            and path == self.prefix + "/api/xqnetwork/get_ipv6_firewall"
            and data is None
            and isinstance(obj, dict)
            and str(obj.get("code")) in ("0", "1")
        ):
            return {"code": int(obj["code"])}
        if not isinstance(obj, dict) or str(obj.get("code")) != "0":
            code = obj.get("code") if isinstance(obj, dict) else None
            if path.endswith("/api/xqsystem/set_country_code") and str(code) == "1606":
                raise RuntimeError(
                    "The router rejected this wireless region (1606). Refresh to check the current region. Signing in again will not enable unsupported regions."
                )
            raise RuntimeError(
                f"Router declined request (code {code}). Check credentials or reconnect."
            )
        return obj

    def login(self, password, username="admin"):
        username = account(username)
        page = self.request("/web", html=True)
        mac, key, mode = login_info(
            page, lambda: self.request("/api/xqsystem/init_info")
        )
        self.client_mac = mac.upper()
        nonce = f"0_{mac}_{int(time.time())}_{secrets.randbelow(10000)}"

        def digest(s):
            return hashlib.new(
                "sha256" if mode == "1" else "sha1", s.encode()
            ).hexdigest()

        result = self.request(
            "/api/xqsystem/login",
            dict(
                username=username,
                logtype=2,
                nonce=nonce,
                password=digest(nonce + digest(password + key)),
            ),
        )
        token = result.get("token", "")
        if not re.fullmatch("[a-zA-Z0-9]+", token):
            raise RuntimeError("Invalid login reply.")
        self.prefix = "/;stok=" + token

    def api(self, path, data=None):
        if not self.prefix:
            raise RuntimeError("Sign in first.")
        if path == "nfc state":
            from management import nfc_state

            return nfc_state(
                self.request(self.prefix + "/web/setting/upgrade", html=True)
            )
        if path == "factory addresses":
            from management import factory_macs

            return factory_macs(
                self.request(self.prefix + "/web/setting/wan", html=True)
            )
        if path == "reboot schedules":
            from management import schedules

            return schedules(self)
        if path == "secondary link speed":
            from advanced import speed

            page = self.request(self.prefix + "/web/setting/wan", html=True)
            return speed(
                page.replace('id="speedselect"', 'id="primary"').replace(
                    'id="wan2_speedselect"', 'id="speedselect"'
                )
            )
        if path == "status led":
            from management import led

            return led(self.request(self.prefix + "/web/setting/upgrade", html=True))
        if path == "wan speed":
            from advanced import speed

            return speed(self.request(self.prefix + "/web/setting/wan", html=True))
        return self.request(self.prefix + "/api/" + path, data)
