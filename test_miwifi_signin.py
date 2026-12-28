import unittest
from unittest.mock import Mock, patch
import router

PAGE = 'let deviceId="11:22:33:44:55:66";const Encrypt={"key":"' + "a" * 32 + '"};'


class SignIn(unittest.TestCase):
    def test_modes_and_username(self):
        for page, size in [
            ("newEncryptMode=0;", 40),
            ('newEncryptMode = parseInt( "1",10 );', 64),
            ('"newEncryptMode":1}', 64),
        ]:
            r = router.Router("192.168.1.1")
            r.request = Mock(side_effect=[PAGE + page, dict(token="session")])
            r.login("fixture", "router user")
            form = r.request.call_args.args[1]
            self.assertEqual(form["username"], "router user")
            self.assertEqual(len(form["password"]), size)
            self.assertEqual(r.request.call_count, 2)

    def test_legacy_page_and_metadata(self):
        for mode in (0, 1):
            r = router.Router("192.168.1.1")
            r.request = Mock(
                side_effect=[PAGE, dict(newEncryptMode=mode), dict(token="session")]
            )
            r.login("fixture")
            self.assertEqual(
                r.request.call_args_list[1].args[0], "/api/xqsystem/init_info"
            )
            self.assertEqual(
                len(r.request.call_args.args[1]["password"]), [40, 64][mode]
            )
        self.assertEqual(
            router.login_info(PAGE + "Sha1.hash(value)", lambda: {})[2], "0"
        )

    def test_no_unknown_fallback(self):
        for tail in [
            "newEncryptMode=2;",
            "newEncryptMode=1;newEncryptMode=0;",
            "newEncryptMode=10;",
            "newEncryptMode=null;",
        ]:
            r = router.Router("192.168.1.1")
            r.request = Mock(return_value=PAGE + tail)
            with self.assertRaises(router.UnsupportedLogin):
                r.login("sample")
            r.request.assert_called_once_with("/web", html=True)

    def test_credentials_separated(self):
        with patch("router._credential") as store:
            router.vault("192.168.1.1")
            default = store.call_args.args[0]
            router.vault("192.168.1.1", username="other")
            self.assertNotEqual(default, store.call_args.args[0])
            self.assertEqual(default, "MyXiaomiRouter/192.168.1.1")
