"""Offline mirror checks. Run with python3 -B scripts/test_mirror.py."""
import concurrent.futures
import hashlib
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
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('mirror', Path(__file__).with_name('mirror-updates.py'))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class TestMirror(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.mirror = m.Mirror(self.root)
        self.payload = b'initial'
        self.version = '1.3.0'
        self.broken = False
        self.limits = m.Limits(self.root/'traffic.json', 65536, 65536, 600)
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
        elif url.endswith('bootstrap.tsv'):
            path.write_text(f'water-liorenna-state\t1\nversion\tlegacy-instance\n{row}\n')
        elif url == m.PAGES+'test.jar':
            path.write_bytes(b'wrong' if self.broken else self.payload)
        else:
            raise AssertionError(url)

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

    def test_limits(self):
        with concurrent.futures.ThreadPoolExecutor(8) as pool:
            self.assertEqual(sum(pool.map(self.limits.reserve, [16384]*8)), 4)
        self.limits.finish(16384, 123, False)
        restarted = m.Limits(self.limits.path, 65536, 65536, 2)
        self.assertEqual(restarted.used, 3*16384+123)
        self.assertFalse(restarted.reserve(16384))
        self.assertEqual([restarted.admit('local') for _ in range(3)], [True, True, False])
        start = time.monotonic()
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            list(pool.map(restarted.throttle, [32768]*2))
        self.assertGreater(time.monotonic()-start, 0.85)

    def test_https(self):
        cert, key = self.root/'cert.pem', self.root/'key.pem'
        subprocess.run(['openssl','req','-newkey','rsa:2048','-nodes','-x509','-days','1',
                        '-subj','/CN=localhost','-out',str(cert),'-keyout',str(key)],
                       check=True, stderr=subprocess.PIPE)
        server = m.Server(('127.0.0.1', 0), m.Handler)
        self.addCleanup(server.server_close)
        server.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server.tls.load_cert_chain(cert, key)
        server.max_age, server.token = 3600, 'a'*64
        server.mirror, server.limits = self.mirror, self.limits
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        ctx = ssl.create_default_context(cafile=str(cert))
        def request(path, method='GET', auth=True):
            conn = http.client.HTTPSConnection('localhost', server.server_port, context=ctx, timeout=3)
            try:
                conn.request(method, m.PREFIX+path, headers={'Authorization':'Bearer '+server.token} if auth else {})
                response = conn.getresponse()
                return response.status, response.read()
            finally:
                conn.close()
        self.assertEqual(request('manifest.tsv', auth=False)[0], 403)
        self.assertEqual(request('../access.token')[0], 404)
        self.assertEqual(request('manifest.tsv', 'HEAD'), (200, b''))
        self.assertEqual(self.limits.used, 0)
        name = 'files/'+hashlib.sha512(self.payload).hexdigest()
        self.assertEqual(request(name), (200, self.payload))
        self.assertEqual(self.limits.used, len(self.payload))
        self.limits.daily_limit = len(self.payload)
        self.assertEqual(request(name)[0], 503)
        self.limits.daily_limit = 65536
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
