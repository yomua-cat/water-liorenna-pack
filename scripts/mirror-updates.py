#!/usr/bin/env python3
"""Mirror only the GitHub-hosted portion of the official update service."""

import argparse
import concurrent.futures
from datetime import datetime, timedelta, timezone
import fcntl
import hmac
import hashlib
import http.server
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import re
import shutil
import socket
import ssl
import subprocess
import tempfile
import threading
import time
from urllib.parse import urlsplit

PAGES = "https://yomua-cat.github.io/water-liorenna-pack/"
RELEASE_PATH = "/yomua-cat/water-liorenna-pack/releases/download/"
PREFIX = "/water-liorenna-pack/"
HASH = re.compile(r"[0-9a-f]{128}\Z")
CHINA = timezone(timedelta(hours=8))


def write_json(path, value):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(temporary, path)


class Limits:
    """Shared application-body bandwidth, daily budget and per-IP request limits."""

    def __init__(self, path, bytes_per_second, daily_bytes, requests_per_minute):
        self.path = path
        self.rate = bytes_per_second
        self.daily_limit = daily_bytes
        self.requests_per_minute = requests_per_minute
        self.lock = threading.Lock()
        self.day = self.today()
        self.used = 0
        self.reserved = 0
        self.requests = 0
        self.completed = 0
        self.clients = {}
        self.tokens = 0.0
        self.updated = time.monotonic()
        if path.exists():
            saved = json.loads(path.read_text(encoding="utf-8"))
            if saved["day"] == self.day:
                # Outstanding reservations from an interrupted process count conservatively.
                self.used = int(saved["bytes"]) + int(saved.get("reserved", 0))
                self.requests = int(saved.get("requests", 0))
                self.completed = int(saved.get("completed", 0))

    @staticmethod
    def today():
        return datetime.now(CHINA).date().isoformat()

    def reset_day(self):
        if self.today() != self.day:
            self.day = self.today()
            self.used = self.requests = self.completed = 0
            # Existing transfers retain their reservation across midnight.

    def save(self):
        write_json(self.path, {"day": self.day, "bytes": self.used,
                             "reserved": self.reserved, "requests": self.requests,
                             "completed": self.completed})

    def admit(self, client):
        with self.lock:
            self.reset_day()
            now = time.monotonic()
            self.clients = {ip: item for ip, item in self.clients.items()
                            if now - item[0] < 60}
            start, count = self.clients.get(client, (now, 0))
            if count >= self.requests_per_minute:
                return False
            self.clients[client] = (start, count + 1)
            self.requests += 1
            return True

    def reserve(self, size):
        with self.lock:
            self.reset_day()
            if self.used + self.reserved + size > self.daily_limit:
                return False
            self.reserved += size
            self.save()
            return True

    def finish(self, reserved, sent, complete):
        with self.lock:
            self.reset_day()
            self.reserved -= reserved
            self.used += sent
            self.completed += int(complete)
            self.save()

    def throttle(self, size):
        while True:
            with self.lock:
                now = time.monotonic()
                self.tokens = min(self.rate, self.tokens + (now - self.updated) * self.rate)
                self.updated = now
                if self.tokens >= size:
                    self.tokens -= size
                    return
                delay = (size - self.tokens) / self.rate
            time.sleep(delay)

    def status(self):
        with self.lock:
            self.reset_day()
            return {"day_china": self.day, "body_bytes": self.used,
                    "reserved_bytes": self.reserved, "requests": self.requests,
                    "completed_responses": self.completed,
                    "bytes_per_second": self.rate, "daily_limit_bytes": self.daily_limit}


def source_kind(url):
    parsed = urlsplit(url)
    if (parsed.scheme != "https" or parsed.username is not None or parsed.password is not None
            or parsed.fragment or parsed.port not in (None, 443)):
        raise ValueError("Invalid upstream URL")
    if parsed.hostname == "cdn.modrinth.com":
        return "modrinth"
    if ((parsed.hostname == "github.com" and parsed.path.startswith(RELEASE_PATH))
            or (parsed.hostname == "yomua-cat.github.io"
                and parsed.path.startswith("/water-liorenna-pack/"))):
        return "github"
    raise ValueError("Unapproved upstream URL")


def records(text, state=False):
    lines = [line for line in text.lstrip("\ufeff").splitlines() if line]
    header = "water-liorenna-state\t1" if state else "water-liorenna-manifest\t1"
    if not lines or lines[0] != header:
        raise ValueError("Invalid metadata header")
    metadata, files, seen = {}, [], set()
    for line in lines[1:]:
        fields = line.split("\t")
        if fields[0] != "file":
            allowed = {"version"} if state else {
                "version", "file-count", "minecraft", "fabric-loader"}
            if (len(fields) != 2 or fields[0] not in allowed or not fields[1]
                    or fields[0] in metadata):
                raise ValueError("Invalid metadata field")
            metadata[fields[0]] = fields[1]
            continue
        if len(fields) != (4 if state else 5):
            raise ValueError("Invalid file record")
        _, path, kind, digest = fields[:4]
        parts = path.split("/")
        if (kind not in {"mod", "resourcepack", "config"} or len(parts) < 2
                or parts[0] != {"mod": "mods", "resourcepack": "resourcepacks",
                                "config": "config"}[kind]
                or any(part in ("", ".", "..") or part.endswith((".", " "))
                       or any(ord(c) < 32 or c in '\\<>:"|?*' for c in part)
                       for part in parts)
                or not HASH.fullmatch(digest) or path in seen):
            raise ValueError("Invalid managed file")
        seen.add(path)
        if not state:
            source_kind(fields[4])
        files.append(fields)
    if not files or "version" not in metadata:
        raise ValueError("Missing version or empty file list")
    if not state:
        if (not {"minecraft", "fabric-loader", "file-count"} <= metadata.keys()
                or not metadata["file-count"].isdigit()
                or int(metadata["file-count"]) != len(files)
                or not any(f[1].startswith("mods/water-liorenna-maintenance-")
                           and f[1].endswith(".jar") and f[2] == "mod" for f in files)):
            raise ValueError("Incomplete manifest")
    return metadata, files


def sha512(path):
    digest = hashlib.sha512()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fetch(url, path, maximum=512 * 1024 * 1024):
    # Use the system's CA store through curl, including on the macOS host.
    subprocess.run([
        "/usr/bin/curl", "-q", "--fail", "--silent", "--show-error", "--location",
        "--proto", "=https", "--proto-redir", "=https",
        "--connect-timeout", "15", "--max-time", "180", "--retry", "2",
        "--max-filesize", str(maximum),
        "--user-agent", "WaterLiorennaMirror/1.0",
        "--output", str(path), url,
    ], check=True, timeout=600)
    if path.stat().st_size > maximum:
        raise ValueError("Upstream file exceeds limit")


class Mirror:
    def __init__(self, root, keep_days=7, keep_snapshots=3):
        self.root = Path(root).resolve()
        self.objects = self.root / "files"
        self.snapshots = self.root / "snapshots"
        self.objects.mkdir(parents=True, exist_ok=True)
        self.snapshots.mkdir(exist_ok=True)
        self.lock = threading.Lock()
        self.keep_days = keep_days
        self.keep_snapshots = keep_snapshots
        self.checked = self.root / "last-sync.json"

    def cache(self, record):
        digest, url = record[3:5]
        target = self.objects / digest
        if target.is_file() and sha512(target) == digest:
            return
        descriptor, name = tempfile.mkstemp(prefix=".download-", dir=self.objects)
        os.close(descriptor)
        temporary = Path(name)
        try:
            fetch(url, temporary)
            if sha512(temporary) != digest:
                raise ValueError("SHA-512 mismatch for " + record[1])
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)

    def sync(self):
        with self.lock, (self.root / ".sync.lock").open("a+") as lock:
            # A manual sync and the background service must never switch snapshots together.
            fcntl.flock(lock, fcntl.LOCK_EX)
            for abandoned in self.snapshots.glob(".sync-*"):
                if abandoned.is_dir() and abandoned.stat().st_mtime < time.time() - 86400:
                    shutil.rmtree(abandoned)
            staging = Path(tempfile.mkdtemp(prefix=".sync-", dir=self.snapshots))
            try:
                fetch(PAGES + "manifest.tsv", staging / "manifest.tsv", 2 * 1024 * 1024)
                fetch(PAGES + "bootstrap.tsv", staging / "bootstrap.tsv", 2 * 1024 * 1024)
                manifest = (staging / "manifest.tsv").read_text(encoding="utf-8")
                metadata, files = records(manifest)
                records((staging / "bootstrap.tsv").read_text(encoding="utf-8"), state=True)
                current = self.root / "current"
                def version_tuple(value):
                    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", value):
                        raise ValueError("Expected a numeric pack version")
                    return tuple(map(int, value.split(".")))
                new_version = version_tuple(metadata["version"])
                if current.is_dir():
                    old_meta, _ = records((current / "manifest.tsv").read_text(encoding="utf-8"))
                    if new_version < version_tuple(old_meta["version"]):
                        raise ValueError("Refusing to publish an older pack version")
                github_files = {f[3]: f for f in files if source_kind(f[4]) == "github"}
                with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
                    list(pool.map(self.cache, github_files.values()))
                if (current.is_dir()
                        and (current / "manifest.tsv").read_bytes()
                        == (staging / "manifest.tsv").read_bytes()
                        and (current / "bootstrap.tsv").read_bytes()
                        == (staging / "bootstrap.tsv").read_bytes()):
                    write_json(self.checked, {"timestamp": time.time()})
                    self.prune()
                    logging.info("Mirror already current")
                    return
                status = {
                    "version": metadata["version"],
                    "synced_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "managed_files": len(files),
                    "mirrored_files": len(github_files),
                    "modrinth_files": sum(source_kind(f[4]) == "modrinth" for f in files),
                }
                (staging / "status.json").write_text(
                    json.dumps(status, ensure_ascii=False) + "\n", encoding="utf-8")
                snapshot = self.snapshots / (str(time.time_ns()) + "-" + hashlib.sha256(
                    manifest.encode()).hexdigest()[:12])
                staging.rename(snapshot)
                link = self.root / ".current-next"
                link.unlink(missing_ok=True)
                link.symlink_to(snapshot.relative_to(self.root), target_is_directory=True)
                os.replace(link, self.root / "current")
                write_json(self.checked, {"timestamp": time.time()})
                self.prune()
                logging.info("Published complete mirror snapshot %s", status)
            finally:
                if staging.exists():
                    shutil.rmtree(staging)

    def prune(self):
        cutoff = time.time() - self.keep_days * 86400
        snapshots = sorted((p for p in self.snapshots.iterdir()
                            if p.is_dir() and not p.name.startswith(".")),
                           key=lambda p: p.name, reverse=True)
        retained = []
        for index, snapshot in enumerate(snapshots):
            if (index < self.keep_snapshots or snapshot.stat().st_mtime >= cutoff
                    or snapshot == (self.root / "current").resolve()):
                retained.append(snapshot)
            else:
                shutil.rmtree(snapshot)
        referenced = set()
        for snapshot in retained:
            _, files = records((snapshot / "manifest.tsv").read_text(encoding="utf-8"))
            referenced.update(f[3] for f in files if source_kind(f[4]) == "github")
        for path in self.objects.iterdir():
            if path.is_file() and path.name not in referenced and path.stat().st_mtime < cutoff:
                path.unlink()

    def public_file(self, url):
        if not url.startswith(PREFIX) or "?" in url or "#" in url:
            return None
        name = url[len(PREFIX):]
        if name in ("manifest.tsv", "bootstrap.tsv"):
            return self.root / "current" / name
        if name.startswith("files/") and HASH.fullmatch(name[6:]):
            return self.objects / name[6:]
        return None


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "WaterLiorennaMirror/1.0"

    def do_HEAD(self):
        self.respond(False)

    def do_GET(self):
        self.respond(True)

    def respond(self, with_body):
        if not self.server.limits.admit(self.client_address[0]):
            self.reject(429, "Request limit reached", 60)
            return
        if not hmac.compare_digest(
                self.headers.get("Authorization", "").encode(),
                ("Bearer " + self.server.token).encode()):
            self.reject(403, "Access denied")
            return
        if self.path in (PREFIX + "manifest.tsv", PREFIX + "bootstrap.tsv"):
            try:
                checked = json.loads(self.server.mirror.checked.read_text())["timestamp"]
                fresh = 0 <= time.time() - checked <= self.server.max_age
            except (OSError, ValueError, KeyError, TypeError):
                fresh = False
            if not fresh:
                self.reject(503, "Upstream synchronization overdue", 300)
                return
        if self.path == PREFIX + "status.json":
            path = self.server.mirror.root / "current" / "status.json"
        else:
            path = self.server.mirror.public_file(self.path)
        try:
            stream = path.open("rb") if path else None
        except FileNotFoundError:
            stream = None
        if stream is None:
            self.reject(404, "Not found")
            return
        reserved, sent = 0, 0
        with stream:
            size = os.fstat(stream.fileno()).st_size
            if with_body:
                if not self.server.limits.reserve(size):
                    self.reject(503, "Daily download budget reached", 3600)
                    return
                reserved = size
            try:
                self.send_response(200)
                self.send_header("Content-Length", str(size))
                self.send_header("Content-Type", "application/octet-stream"
                                 if path.parent.name == "files"
                                 else "application/json; charset=utf-8" if path.name == "status.json"
                                 else "text/plain; charset=utf-8")
                self.send_header("Cache-Control", "private, max-age=31536000, immutable"
                                 if path.parent.name == "files" else "no-cache")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                if with_body:
                    for chunk in iter(lambda: stream.read(65536), b""):
                        self.server.limits.throttle(len(chunk))
                        # Count attempted bytes conservatively on a partial socket write.
                        sent += len(chunk)
                        self.wfile.write(chunk)
            except (ConnectionError, socket.timeout, ssl.SSLError):
                with_body = False
            finally:
                self.server.limits.finish(reserved, sent, with_body and sent == size)
                logging.info("response status=200 body_bytes=%s complete=%s",
                             sent, with_body and sent == size)

    def send_error(self, code, message=None, explain=None):
        # Unsupported methods and malformed HTTP receive no reflection body.
        self.reject(code, "Unsupported or malformed request")

    def reject(self, status, message, retry=None):
        self.send_response(status)
        self.send_header("Content-Length", "0")
        if retry:
            self.send_header("Retry-After", str(retry))
        self.end_headers()
        logging.info("rejected status=%s reason=%s", status, message)

    def log_message(self, message, *args):
        # Do not persist Authorization headers or untrusted request text.
        pass


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, handler, connections=8, per_ip=2):
        super().__init__(address, handler)
        self.connection_limit = connections
        self.per_ip_limit = per_ip
        self.active = {}
        self.active_lock = threading.Lock()

    def process_request(self, request, address):
        with self.active_lock:
            current = self.active.get(address[0], 0)
            if sum(self.active.values()) >= self.connection_limit or current >= self.per_ip_limit:
                self.shutdown_request(request)
                return
            self.active[address[0]] = current + 1
        try:
            super().process_request(request, address)
        except Exception:
            self.release(address)
            raise

    def release(self, address):
        with self.active_lock:
            count = self.active[address[0]] - 1
            if count:
                self.active[address[0]] = count
            else:
                del self.active[address[0]]

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.release(address)

    # Handshake inside a request thread so a stalled client cannot block accepts.
    def finish_request(self, request, address):
        request.settimeout(10)
        try:
            with self.tls.wrap_socket(request, server_side=True) as connection:
                connection.settimeout(30)
                self.RequestHandlerClass(connection, address, self)
        except (ssl.SSLError, socket.timeout, ConnectionError) as error:
            logging.info("Closed client connection: %s", error)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--sync-only", action="store_true")
    parser.add_argument("--bind", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8101)
    parser.add_argument("--interval", type=int, default=300)
    parser.add_argument("--cert", type=Path)
    parser.add_argument("--key", type=Path)
    parser.add_argument("--token-file", type=Path)
    parser.add_argument("--bytes-per-second", type=int, default=2 * 1024 * 1024)
    parser.add_argument("--daily-bytes", type=int, default=5 * 1024 ** 3)
    parser.add_argument("--connections", type=int, default=8)
    parser.add_argument("--per-ip", type=int, default=2)
    parser.add_argument("--requests-per-minute", type=int, default=600)
    parser.add_argument("--keep-days", type=int, default=7)
    parser.add_argument("--keep-snapshots", type=int, default=3)
    parser.add_argument("--log-file", type=Path)
    args = parser.parse_args()
    handler = (RotatingFileHandler(args.log_file, maxBytes=5 * 1024 * 1024, backupCount=4)
               if args.log_file else logging.StreamHandler())
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[handler])
    if args.keep_days < 1 or args.keep_snapshots < 2:
        parser.error("Retain at least two snapshots and one day of history")
    mirror = Mirror(args.root, args.keep_days, args.keep_snapshots)
    if args.sync_only:
        mirror.sync()
        return
    if (not args.cert or not args.key or not args.token_file
            or not 1 <= args.port <= 65535 or args.interval < 30
            or args.bytes_per_second < 65536 or args.daily_bytes < 65536
            or min(args.connections, args.per_ip, args.requests_per_minute) < 1):
        parser.error("Invalid serve settings; certificate, key and token file are required")
    token = args.token_file.read_text().strip()
    if not re.fullmatch(r"[0-9a-f]{64}", token):
        parser.error("The access token must contain 64 hexadecimal characters")
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.minimum_version = ssl.TLSVersion.TLSv1_2
    tls.load_cert_chain(args.cert, args.key)
    server = Server((args.bind, args.port), Handler, args.connections, args.per_ip)
    server.mirror = mirror
    server.max_age = max(3600, args.interval * 3)
    server.tls = tls
    server.token = token
    server.limits = Limits(args.root / "traffic.json", args.bytes_per_second,
                           args.daily_bytes, args.requests_per_minute)

    def synchronize():
        while True:
            try:
                mirror.sync()
            except Exception:
                logging.exception("Sync failed; retaining the last complete snapshot")
            time.sleep(args.interval)

    threading.Thread(target=synchronize, name="mirror-sync", daemon=True).start()
    def record_traffic():
        while True:
            time.sleep(60)
            logging.info("Traffic %s", server.limits.status())

    threading.Thread(target=record_traffic, name="traffic-log", daemon=True).start()
    logging.info("Serving HTTPS on %s:%s, path %s", args.bind, args.port, PREFIX)
    server.serve_forever()


if __name__ == "__main__":
    main()
