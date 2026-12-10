import contextlib
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import domain


class DomainChange(unittest.TestCase):
    def setUp(self):
        stack = self.enterContext if hasattr(self, "enterContext") else self._enter
        tmp = Path(stack(tempfile.TemporaryDirectory()))
        self.state = tmp / "state"
        self.state.mkdir()
        app = tmp / "app"
        app.mkdir()
        self.hook = tmp / "hooks" / "deploy"
        for f in [app/".personal-v1", self.state/".personal-v1", self.state/"configured"]:
            f.touch()
        self.access = self.state/"access.txt"
        self.access.write_text("面板地址：http://127.0.0.1:35000/kept/\n账号：first\n先在自己电脑建立 SSH 隧道：ssh ...\n", encoding="utf-8")
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""create table settings (key text primary key,value text);
            insert into settings values('webPort','35000'),('webBasePath','/kept/'),('webListen','127.0.0.1'),
            ('subPort','35001'),('subDomain','old.example'),('subURI','https://custom.example/sub/');
            create table nodes (name text); insert into nodes values('existing-node');""")
        self.commands = []
        self.handshakes = []
        def directory(p):
            p.mkdir(exist_ok=True)
            return 0
        for k, v in dict(STATE=self.state, APP=app, HOOK=self.hook, switch_lock=contextlib.nullcontext,
                         certificate=lambda _: (b"cert", b"key"), tls_directory=directory,
                         service_db=lambda action, data=None: domain.db_step(self.db, action, data),
                         run=lambda *args: self.commands.append(args),
                         probe=lambda *a: self.handshakes.append(a),
                         atomic=lambda path, data, mode, gid: path.write_bytes(data)).items():
            stack(patch.object(domain, k, v))

    def _enter(self, cm):
        value = cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)
        return value

    def test_first_bind_and_change(self):
        for host in ("one.example", "two.example"):
            domain.bind(host)
            self.assertEqual(self.handshakes[-1], (host, [("127.0.0.1", 35000), ("127.0.0.1", 35001)]))
            text = self.access.read_text(encoding="utf-8")
            self.assertIn("https://" + host + ":35000/kept/", text)
            self.assertIn("账号：first", text)
            self.assertNotIn("SSH", text)
            self.assertEqual((self.state/"domain").read_text().strip(), host)
            self.assertEqual(domain.db_step(self.db, "read", None)["before"]["subDomain"], host)
        self.assertTrue(domain.db_step(self.db, "read", None)["customURI"])
        self.assertEqual(self.db.execute("select * from nodes").fetchone(), ("existing-node",))

    def test_bad_certificate_does_not_stop_service(self):
        with patch.object(domain, "certificate", side_effect=ValueError("ACME failed")), self.assertRaises(ValueError):
            domain.bind("one.example")
        self.assertNotIn(("systemctl", "stop", domain.UNIT), self.commands)

    def test_failed_tls_restores_http_and_existing_https(self):
        for old_domain in ("", "old.example"):
            if old_domain:
                domain.bind(old_domain)
            before = list(self.db.execute("select * from settings order by key"))
            access = self.access.read_bytes()
            with patch.object(domain, "probe", side_effect=OSError("TLS failed")), self.assertRaises(OSError):
                domain.bind("broken.example")
            self.assertEqual(list(self.db.execute("select * from settings order by key")), before)
            self.assertEqual(self.access.read_bytes(), access)
            self.assertEqual(self.hook.exists(), bool(old_domain))
            self.assertEqual((self.state/"domain").exists(), bool(old_domain))
            if old_domain:
                self.assertEqual((self.state/"domain").read_text().strip(), old_domain)
            self.assertEqual(self.commands[-1], ("systemctl", "start", domain.UNIT))

    def test_reject_bad_input(self):
        for host in ("https://a.example", "127.0.0.1", "-a.example", "../domain", "a.example:80"):
            with self.assertRaises(ValueError):
                domain.bind(host)
        self.assertFalse(self.commands)


if __name__ == "__main__":
    unittest.main()
