import unittest
from unittest.mock import patch
import dns.message
import dns.rrset
import printer_mdns as md


class Discovery(unittest.TestCase):
    def response(self, service="_ipp", ttl=60):
        name = service + "._tcp.local."
        packet = dns.message.make_response(dns.message.make_query(name, "PTR"))
        packet.answer.append(dns.rrset.from_text(name, ttl, "IN", "PTR", r"Office\032Jet." + name))
        return packet.to_wire()

    def test_service_filter(self):
        for service in md.SERVICES:
            self.assertEqual(list(md.advertised(self.response(service))), [("Office Jet", service)])
        self.assertFalse(list(md.advertised(self.response("_http"))))
        self.assertFalse(list(md.advertised(self.response(ttl=0))))

    def test_discovery_merges_and_skips_malformed(self):
        source = ("192.168.1.4", 5353)
        with patch.object(md.socket, "socket") as factory:
            sock = factory.return_value.__enter__.return_value
            sock.getsockname.return_value = ("192.168.1.10", 0)
            sock.recvfrom.side_effect = [(b"bad", source), (self.response(), source),
                                         (self.response("_ipps"), source), TimeoutError(), TimeoutError()]
            found = md.discover("192.168.1.1")
        self.assertEqual(found[source[0]]["services"], {"_ipp", "_ipps"})
        self.assertEqual(len(found), 1)

    def test_unavailable(self):
        with patch.object(md.socket, "socket", side_effect=OSError()):
            self.assertEqual(md.discover("192.168.1.1"), {})
