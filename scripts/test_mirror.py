"""Offline mirror checks. Run with python3 -B scripts/test_mirror.py."""
import concurrent.futures
import hashlib
import hmac
import http.client
import importlib.util
import os
from pathlib import Path
import socket
import ssl
import subprocess
import tempfile
import threading
import time
import uuid
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('mirror', Path(__file__).with_name('mirror-updates.py'))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
TEST_KEY = bytes.fromhex("11" * 32)


def signed_ticket(player="12345678-1234-1234-1234-123456789abc", issued=None,
                  nonce=None, lifetime=3600):
    issued = int(time.time()) if issued is None else issued
    nonce = "22" * 16 if nonce is None else nonce
    fields = ["v1", str(uuid.UUID(player)), str(issued), str(issued + lifetime), nonce]
    payload = ".".join(fields)
    signature = hmac.new(TEST_KEY, payload.encode("ascii"), hashlib.sha256).hexdigest()
    return payload + "." + signature


class TestMirror(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.mirror = m.Mirror(self.root)
        self.payload = b'initial'
        self.version = '1.3.0'
        self.broken = False
        self.limits = m.Limits(self.root/'traffic.json', 65536, 65536, 600, 65536)
        mock = patch.object(m, 'fetch', self.fetch)
        mock.start()
        self.addCleanup(mock.stop)
        self.mirror.sync()

    def fetch(self, url, path, *args):
        digest = hashlib.sha512(self.payload).hexdigest()
        row = f'file\tmods/water-liorenna-maintenance-test.jar\tmod\t{digest}'
        if url.endswith('manifest.tsv'):
            path.write_text(f'water-liorenna-manifest\t1\nversion\t{self.version}\nminecraft\t1.21.11\n'
                            f'fabric-loader\t0.20.1\nfile-count\t2\n{row}\t{m.PAGES}test.jar\n'
                            f'file\tmods/test.jar\tmod\t{"0"*128}\thttps://cdn.modrinth.com/test.jar\n')
        elif url.endswith('manifest.tsv.sig') or url.endswith('bootstrap.tsv.sig'):
            path.write_text("fixture-signature\n")
        elif url.endswith('bootstrap.tsv'):
            path.write_text(f'water-liorenna-state\t1\nversion\tlegacy-instance\n{row}\n')
        elif url == m.PAGES+'test.jar':
            path.write_bytes(b'wrong' if self.broken else self.payload)
        else:
            raise AssertionError(url)

    def test_sync_restores_missing_signature_sidecar(self):
        (self.root/'current'/'manifest.tsv.sig').unlink()
        self.mirror.sync()
        self.assertTrue((self.root/'current'/'manifest.tsv.sig').is_file())
        self.assertTrue((self.root/'current'/'bootstrap.tsv.sig').is_file())

    def test_publish_retention(self):
        current = self.root/'current'
        old = current.resolve()
        self.mirror.sync()
        self.assertEqual(old, current.resolve())
        self.payload = b'next'
        self.broken = True
        with self.assertRaises(ValueError):
            self.mirror.sync()
        self.version = '1.2.9'
        self.broken = False
        with self.assertRaises(ValueError):
            self.mirror.sync()
        self.assertEqual(old, current.resolve())
        for i in range(1, 4):
            self.payload = bytes([i])
            self.version = '1.3.'+str(i)
            self.mirror.sync()
        self.assertTrue(old.exists())
        for folder in [self.mirror.snapshots, self.mirror.objects]:
            for item in folder.iterdir():
                os.utime(item, (1, 1))
        self.mirror.prune()
        self.assertFalse(old.exists())
        self.assertEqual(len(list(self.mirror.objects.iterdir())), 3)
        self.assertTrue((current/'manifest.tsv').exists())
        self.assertTrue((current/'manifest.tsv.sig').exists())

    def test_limits(self):
        with concurrent.futures.ThreadPoolExecutor(8) as pool:
            self.assertEqual(sum(pool.map(
                lambda index: self.limits.reserve(16384, f"player-{index}"), range(8))), 4)
        self.limits.finish(16384, 123, False, "player-0")
        restarted = m.Limits(self.limits.path, 65536, 65536, 2)
        self.assertEqual(restarted.used, 3*16384+123)
        self.assertFalse(restarted.reserve(16384, "another-player"))
        self.assertEqual([restarted.admit('local') for _ in range(3)], [True, True, False])
        start = time.monotonic()
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            list(pool.map(restarted.throttle, [32768]*2))
        self.assertGreater(time.monotonic()-start, 0.85)

    def test_player_quota(self):
        limits = m.Limits(self.root/'player-traffic.json', 65536, 65536, 600, 16)
        self.assertTrue(limits.reserve(12, "player-a"))
        self.assertFalse(limits.reserve(5, "player-a"))
        self.assertTrue(limits.reserve(12, "player-b"))
        limits.finish(12, 12, True, "player-a")
        self.assertTrue(limits.reserve(4, "player-a"))

    def test_ticket_validation(self):
        now = int(time.time())
        ticket = signed_ticket(issued=now)
        subject = m.validate_ticket("Bearer " + ticket, TEST_KEY, now)
        self.assertIsNotNone(subject)
        renewed = signed_ticket(issued=now, nonce="33" * 16)
        self.assertEqual(m.validate_ticket("Bearer " + renewed, TEST_KEY, now), subject)
        other_player = signed_ticket(
            player="aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa", issued=now)
        self.assertNotEqual(m.validate_ticket("Bearer " + other_player, TEST_KEY, now), subject)
        fixture = signed_ticket(issued=1800000000, lifetime=86400)
        self.assertEqual(
            fixture.rsplit(".", 1)[1],
            "bedefa291e4c5b0931c4b7eefe29094a1f8a4b345f1e4426eeba09eed4bab3d7")
        self.assertIsNotNone(m.validate_ticket(
            "Bearer " + fixture, TEST_KEY, 1800000100))
        self.assertIsNone(m.validate_ticket("Bearer " + ticket, bytes.fromhex("33" * 32), now))
        self.assertIsNone(m.validate_ticket("Bearer " + signed_ticket(issued=now - 90000),
                                            TEST_KEY, now))
        self.assertIsNone(m.validate_ticket("Bearer malformed", TEST_KEY, now))

    def test_ticket_key_file_permissions(self):
        path = self.root/'ticket.key'
        path.write_text(TEST_KEY.hex())
        path.chmod(0o600)
        self.assertEqual(m.load_ticket_key(path), TEST_KEY)
        if os.name == 'posix':
            path.chmod(0o644)
            with self.assertRaises(ValueError):
                m.load_ticket_key(path)

    def test_upstream_redirect_allowlist(self):
        current = "https://github.com/yomua-cat/water-liorenna-pack/releases/download/v1/file.jar"
        safe = m.checked_redirect(
            current, "https://release-assets.githubusercontent.com/assets/file?sig=opaque")
        self.assertTrue(safe.startswith("https://release-assets.githubusercontent.com/"))
        for location in (
                "https://127.0.0.1/private",
                "https://githubusercontent.com.evil.example/file",
                "http://release-assets.githubusercontent.com/file",
                "https://release-assets.githubusercontent.com:8443/file"):
            with self.assertRaises(ValueError):
                m.checked_redirect(current, location)

    def test_rejection_log_retention(self):
        base = self.root/'mirror-rejected'
        today = m.datetime.now(m.CHINA).date()
        expired = base.with_name(f"{base.stem}-{(today-m.timedelta(days=8)).strftime('%Y%m%d')}.log")
        recent = base.with_name(f"{base.stem}-{(today-m.timedelta(days=6)).strftime('%Y%m%d')}.log")
        expired.write_text("old source_ip=203.0.113.1\n")
        recent.write_text("recent source_ip=203.0.113.2\n")
        m.RejectionAudit(base)
        self.assertFalse(expired.exists())
        self.assertTrue(recent.exists())

    def test_rejection_log_deduplicates_sources(self):
        audit = m.RejectionAudit(self.root/'audit')
        audit.record("203.0.113.7", 403, "Access denied")
        audit.record("203.0.113.7", 403, "Access denied")
        audit.record("203.0.113.7", 429, "Request limit reached")
        files = list(self.root.glob('audit-*.log'))
        self.assertEqual(len(files), 1)
        lines = files[0].read_text().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertTrue(all("source_ip=203.0.113.7" in line for line in lines))

    def test_https(self):
        cert, key = self.root/'cert.pem', self.root/'key.pem'
        subprocess.run(['openssl','req','-newkey','rsa:2048','-nodes','-x509','-days','1',
                        '-subj','/CN=localhost','-out',str(cert),'-keyout',str(key)],
                       check=True, stderr=subprocess.PIPE)
        server = m.Server(('127.0.0.1', 0), m.Handler)
        self.addCleanup(server.server_close)
        server.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server.tls.load_cert_chain(cert, key)
        server.max_age, server.ticket_key = 3600, TEST_KEY
        server.mirror, server.limits = self.mirror, self.limits
        server.reject_audit = m.RejectionAudit(self.root/'mirror-rejected')
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        ctx = ssl.create_default_context(cafile=str(cert))
        valid_ticket = signed_ticket()
        def request(path, method='GET', ticket=valid_ticket):
            conn = http.client.HTTPSConnection('localhost', server.server_port, context=ctx, timeout=3)
            try:
                headers = {'Authorization': 'Bearer ' + ticket} if ticket else {}
                conn.request(method, m.PREFIX+path, headers=headers)
                response = conn.getresponse()
                return response.status, response.read()
            finally:
                conn.close()
        self.assertEqual(request('manifest.tsv', ticket=None)[0], 403)
        self.assertEqual(request('manifest.tsv', ticket='not-a-ticket')[0], 403)
        rejected = list(self.root.glob('mirror-rejected-*.log'))
        self.assertTrue(rejected)
        self.assertIn('source_ip=127.0.0.1', rejected[0].read_text())
        self.assertNotIn(valid_ticket, rejected[0].read_text())
        self.assertEqual(request('../access.token')[0], 404)
        with self.assertLogs(level="INFO") as captured:
            self.assertEqual(request('manifest.tsv', 'HEAD'), (200, b''))
            for _ in range(100):
                if any("request player=" in line for line in captured.output):
                    break
                time.sleep(0.01)
        success_lines = [line for line in captured.output if "request player=" in line]
        self.assertTrue(success_lines)
        self.assertIn("type=manifest", success_lines[0])
        self.assertNotIn("source_ip=", success_lines[0])
        self.assertNotIn(valid_ticket, success_lines[0])
        self.assertEqual(self.limits.used, 0)
        name = 'files/'+hashlib.sha512(self.payload).hexdigest()
        self.assertEqual(request(name), (200, self.payload))
        self.assertEqual(self.limits.used, len(self.payload))
        self.limits.daily_limit = len(self.payload)
        self.limits.player_daily_limit = len(self.payload)
        self.assertEqual(request(name)[0], 503)
        self.limits.daily_limit = 65536
        self.limits.player_daily_limit = 65536
        m.write_json(self.mirror.checked, {'timestamp':1})
        self.assertEqual(request('manifest.tsv')[0], 503)
        self.mirror.sync()
        held = [socket.create_connection(server.server_address, timeout=2) for _ in range(2)]
        try:
            with self.assertRaises((ssl.SSLError, ConnectionError)):
                request('manifest.tsv')
        finally:
            for client in held:
                client.close()
        for _ in range(100):
            if not server.active:
                break
            time.sleep(0.01)
        self.assertFalse(server.active)
        self.assertEqual(request('manifest.tsv')[0], 200)


if __name__ == '__main__':
    unittest.main()
