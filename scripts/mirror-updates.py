#!/usr/bin/env python3
"""Mirror only the GitHub-hosted portion of the official update service."""

import argparse
import concurrent.futures
from datetime import datetime, timedelta, timezone
import fcntl
import hmac
import hashlib
import http.server
import ipaddress
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import re
import shutil
import socket
import ssl
import stat
import subprocess
import tempfile
import threading
import time
import uuid
from urllib.parse import urljoin, urlsplit

PAGES = "https://yomua-cat.github.io/water-liorenna-pack/"
RELEASE_PATH = "/yomua-cat/water-liorenna-pack/releases/download/"
PREFIX = "/water-liorenna-pack/"
HASH = re.compile(r"[0-9a-f]{128}\Z")
TICKET_VERSION = "v1"
TICKET_MAX_AGE = 24 * 60 * 60
PLAYER_DAILY_DEFAULT = 64 * 1024 ** 2
CHINA = timezone(timedelta(hours=8))


def write_json(path, value, mode=None):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False) + "\n", encoding="utf-8")
    if mode is not None and os.name == "posix":
        os.chmod(temporary, mode)
    os.replace(temporary, path)


class Limits:
    """Shared bandwidth, global and per-player byte budgets, and per-IP request limits."""

    def __init__(self, path, bytes_per_second, daily_bytes, requests_per_minute,
                 per_player_daily_bytes=PLAYER_DAILY_DEFAULT):
        self.path = path
        self.rate = bytes_per_second
        self.daily_limit = daily_bytes
        self.player_daily_limit = per_player_daily_bytes
        self.requests_per_minute = requests_per_minute
        self.lock = threading.Lock()
        self.day = self.today()
        self.used = 0
        self.reserved = 0
        self.requests = 0
        self.completed = 0
        self.player_used = {}
        self.player_reserved = {}
        self.clients = {}
        self.tokens = 0.0
        self.updated = time.monotonic()
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError("Traffic state path must be a regular file.")
        if path.exists():
            if os.name == "posix":
                os.chmod(path, 0o600)
            saved = json.loads(path.read_text(encoding="utf-8"))
            if saved["day"] == self.day:
                # Outstanding reservations from an interrupted process count conservatively.
                self.used = int(saved["bytes"]) + int(saved.get("reserved", 0))
                self.requests = int(saved.get("requests", 0))
                self.completed = int(saved.get("completed", 0))
                self.player_used = {
                    subject: int(amount) + int(saved.get("player_reserved", {}).get(subject, 0))
                    for subject, amount in saved.get("players", {}).items()
                }
                for subject, amount in saved.get("player_reserved", {}).items():
                    if subject not in self.player_used:
                        self.player_used[subject] = int(amount)

    @staticmethod
    def today():
        return datetime.now(CHINA).date().isoformat()

    def reset_day(self):
        if self.today() != self.day:
            self.day = self.today()
            self.used = self.requests = self.completed = 0
            self.player_used = {}
            # Existing transfers retain their reservation across midnight.

    def save(self):
        write_json(self.path, {"day": self.day, "bytes": self.used,
                              "reserved": self.reserved, "requests": self.requests,
                              "completed": self.completed, "players": self.player_used,
                              "player_reserved": self.player_reserved}, mode=0o600)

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

    def reserve(self, size, subject):
        with self.lock:
            self.reset_day()
            if (self.used + self.reserved + size > self.daily_limit
                    or self.player_used.get(subject, 0)
                    + self.player_reserved.get(subject, 0) + size > self.player_daily_limit):
                return False
            self.reserved += size
            self.player_reserved[subject] = self.player_reserved.get(subject, 0) + size
            self.save()
            return True

    def finish(self, reserved, sent, complete, subject):
        with self.lock:
            self.reset_day()
            self.reserved -= reserved
            self.used += sent
            self.completed += int(complete)
            player_reserved = max(0, self.player_reserved.get(subject, 0) - reserved)
            if player_reserved:
                self.player_reserved[subject] = player_reserved
            else:
                self.player_reserved.pop(subject, None)
            if sent:
                self.player_used[subject] = self.player_used.get(subject, 0) + sent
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
                    "bytes_per_second": self.rate, "daily_limit_bytes": self.daily_limit,
                    "per_player_daily_limit_bytes": self.player_daily_limit,
                    "players_with_downloads": len(self.player_used)}


def validate_ticket(header, key, now=None):
    if not isinstance(header, str) or not header.startswith("Bearer "):
        return None
    token = header[7:]
    if len(token) > 256:
        return None
    fields = token.split(".")
    if len(fields) != 6 or fields[0] != TICKET_VERSION:
        return None
    _, player, issued_text, expires_text, nonce, signature = fields
    try:
        parsed = str(uuid.UUID(player))
        issued = int(issued_text)
        expires = int(expires_text)
    except (ValueError, AttributeError):
        return None
    if (parsed != player or not re.fullmatch(r"[0-9]{10}", issued_text)
            or not re.fullmatch(r"[0-9]{10}", expires_text)
            or not re.fullmatch(r"[0-9a-f]{32}", nonce)
            or not re.fullmatch(r"[0-9a-f]{64}", signature)):
        return None
    current = int(time.time()) if now is None else now
    if (issued > current + 60 or expires <= current
            or expires - issued < 1 or expires - issued > TICKET_MAX_AGE
            or current - issued > TICKET_MAX_AGE):
        return None
    payload = ".".join(fields[:-1]).encode("ascii")
    expected = hmac.new(key, payload, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        return None
    subject = hmac.new(key, b"player-log-v1\0" + player.encode("ascii"),
                       hashlib.sha256).hexdigest()[:20]
    return subject


def load_ticket_key(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 128:
        raise ValueError("Ticket key must be a small regular file, not a symlink.")
    mode = stat.S_IMODE(path.stat().st_mode)
    if os.name == "posix" and mode & 0o077:
        raise ValueError("Ticket key file must not be accessible by group or other users.")
    value = path.read_text(encoding="ascii").strip()
    if not re.fullmatch(r"[0-9a-fA-F]{64}", value):
        raise ValueError("Ticket key file must contain 64 hexadecimal characters.")
    return bytes.fromhex(value)


class RejectionAudit:
    """Raw source IPs are written only to seven-day rejection logs."""

    DAILY_UNIQUE_RECORD_LIMIT = 10_000

    def __init__(self, base_path):
        self.base_path = Path(base_path) if base_path else None
        self.lock = threading.Lock()
        self.day = datetime.now(CHINA).date()
        self.seen = set()
        self.capped = False
        if self.base_path is not None:
            self.base_path.parent.mkdir(parents=True, exist_ok=True)
        self.prune()

    def prune(self):
        if self.base_path is None:
            return
        with self.lock:
            self._prune()

    def _prune(self):
        cutoff = datetime.now(CHINA).date() - timedelta(days=6)
        prefix = self.base_path.stem + "-"
        for path in self.base_path.parent.glob(prefix + "*.log"):
            match = re.fullmatch(re.escape(prefix) + r"(\d{8})\.log", path.name)
            if match:
                try:
                    if datetime.strptime(match.group(1), "%Y%m%d").date() < cutoff:
                        path.unlink(missing_ok=True)
                except (OSError, ValueError):
                    pass

    def record(self, source_ip, status, reason):
        if self.base_path is None:
            return
        try:
            safe_ip = str(ipaddress.ip_address(source_ip))
        except ValueError:
            safe_ip = "invalid"
        now = datetime.now(CHINA)
        path = self.base_path.with_name(
            f"{self.base_path.stem}-{now.strftime('%Y%m%d')}.log")
        with self.lock:
            self._prune()
            if now.date() != self.day:
                self.day = now.date()
                self.seen.clear()
                self.capped = False
            identity = (safe_ip, int(status), str(reason))
            if identity in self.seen:
                return
            if len(self.seen) >= self.DAILY_UNIQUE_RECORD_LIMIT:
                if not self.capped:
                    logging.warning("Rejected-source detail limit reached for the day.")
                    self.capped = True
                return
            self.seen.add(identity)
            new_file = not path.exists()
            with path.open("a", encoding="utf-8") as log:
                if new_file:
                    os.chmod(path, 0o600)
                log.write(f"{now.isoformat(timespec='seconds')} source_ip={safe_ip} "
                          f"status={int(status)} reason={reason}\n")


def source_kind(url):
    parsed = urlsplit(url)
    if (parsed.scheme != "https" or parsed.username is not None or parsed.password is not None
            or parsed.query or parsed.fragment or parsed.port not in (None, 443)):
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


def checked_redirect(current, location):
    target = urljoin(current, location)
    parsed = urlsplit(target)
    try:
        port = parsed.port
    except ValueError:
        raise ValueError("Invalid upstream redirect")
    host = (parsed.hostname or "").lower()
    if (parsed.scheme != "https" or parsed.username is not None or parsed.password is not None
            or parsed.fragment or port not in (None, 443)
            or any(ord(char) < 32 or ord(char) == 127 for char in target)
            or not (host in {"github.com", "yomua-cat.github.io"}
                    or host.endswith(".githubusercontent.com"))):
        raise ValueError("Unapproved upstream redirect")
    return target


def fetch(url, path, maximum=512 * 1024 * 1024):
    current = url
    for redirects in range(6):
        parsed = urlsplit(current)
        try:
            port = parsed.port
        except ValueError:
            raise ValueError("Invalid upstream URL")
        host = (parsed.hostname or "").lower()
        allowed_host = host in {"github.com", "yomua-cat.github.io"}
        if redirects > 0:
            allowed_host = allowed_host or host.endswith(".githubusercontent.com")
        if (parsed.scheme != "https" or parsed.username is not None or parsed.password is not None
                or parsed.fragment or port not in (None, 443)
                or not allowed_host):
            raise ValueError("Unapproved upstream URL or redirect")

        path.unlink(missing_ok=True)
        try:
            result = subprocess.run([
                "/usr/bin/curl", "-q", "--config", "-", "--fail", "--silent", "--show-error",
                "--max-redirs", "0", "--proto", "=https",
                "--connect-timeout", "15", "--max-time", "180", "--retry", "2",
                "--max-filesize", str(maximum),
                "--user-agent", "WaterLiorennaMirror/1.0",
                "--output", str(path), "--write-out", "%{http_code}\n%{redirect_url}",
            ], input='url = "' + current.replace("\\", "\\\\").replace('"', '\\"') + '"\n',
                capture_output=True, text=True, timeout=600, check=False)
        except subprocess.TimeoutExpired:
            raise ValueError("Upstream download timed out") from None
        if result.returncode != 0:
            raise ValueError(f"Upstream download failed (curl exit {result.returncode}).")
        status, _, location = result.stdout.partition("\n")
        if status == "200":
            break
        if status not in {"301", "302", "303", "307", "308"} or not location or redirects == 5:
            raise ValueError("Upstream returned an unusable response.")
        current = checked_redirect(current, location.strip())
    else:
        raise ValueError("Too many upstream redirects.")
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
                fetch(PAGES + "manifest.tsv.sig", staging / "manifest.tsv.sig", 1024)
                fetch(PAGES + "bootstrap.tsv", staging / "bootstrap.tsv", 2 * 1024 * 1024)
                fetch(PAGES + "bootstrap.tsv.sig", staging / "bootstrap.tsv.sig", 1024)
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
                metadata_names = (
                    "manifest.tsv", "manifest.tsv.sig",
                    "bootstrap.tsv", "bootstrap.tsv.sig",
                )
                if (current.is_dir()
                        and all((current / name).is_file()
                                and (current / name).read_bytes()
                                == (staging / name).read_bytes()
                                for name in metadata_names)):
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
        if name in ("manifest.tsv", "manifest.tsv.sig", "bootstrap.tsv", "bootstrap.tsv.sig"):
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
        source_ip = self.client_address[0]
        if not self.server.limits.admit(source_ip):
            self.reject(429, "Request limit reached", 60)
            return
        subject = validate_ticket(self.headers.get("Authorization", ""), self.server.ticket_key)
        if subject is None:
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
            request_type = "status"
        elif self.path == PREFIX + "manifest.tsv":
            path = self.server.mirror.public_file(self.path)
            request_type = "manifest"
        elif self.path == PREFIX + "bootstrap.tsv":
            path = self.server.mirror.public_file(self.path)
            request_type = "bootstrap"
        elif self.path == PREFIX + "manifest.tsv.sig":
            path = self.server.mirror.public_file(self.path)
            request_type = "manifest-signature"
        elif self.path == PREFIX + "bootstrap.tsv.sig":
            path = self.server.mirror.public_file(self.path)
            request_type = "bootstrap-signature"
        elif self.path.startswith(PREFIX + "files/"):
            path = self.server.mirror.public_file(self.path)
            request_type = "file"
        else:
            path = self.server.mirror.public_file(self.path)
            request_type = "other"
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
                if not self.server.limits.reserve(size, subject):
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
                self.server.limits.finish(reserved, sent, with_body and sent == size, subject)
                logging.info("request player=%s type=%s status=200 body_bytes=%s complete=%s",
                             subject, request_type, sent, with_body and sent == size)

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
        self.server.reject_audit.record(self.client_address[0], status, message)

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
                self.reject_audit.record(address[0], 429, "connection_limit")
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
            self.reject_audit.record(address[0], 400, "tls_handshake")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--sync-only", action="store_true")
    parser.add_argument("--bind", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8101)
    parser.add_argument("--interval", type=int, default=300)
    parser.add_argument("--cert", type=Path)
    parser.add_argument("--key", type=Path)
    parser.add_argument("--ticket-key-file", type=Path)
    parser.add_argument("--bytes-per-second", type=int, default=2 * 1024 * 1024)
    parser.add_argument("--daily-bytes", type=int, default=5 * 1024 ** 3)
    parser.add_argument("--per-player-daily-bytes", type=int, default=PLAYER_DAILY_DEFAULT)
    parser.add_argument("--connections", type=int, default=8)
    parser.add_argument("--per-ip", type=int, default=2)
    parser.add_argument("--requests-per-minute", type=int, default=600)
    parser.add_argument("--keep-days", type=int, default=7)
    parser.add_argument("--keep-snapshots", type=int, default=3)
    parser.add_argument("--log-file", type=Path)
    parser.add_argument("--reject-log-file", type=Path)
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
    if (not args.cert or not args.key or not args.ticket_key_file
            or not 1 <= args.port <= 65535 or args.interval < 30
            or args.bytes_per_second < 65536 or args.daily_bytes < 65536
            or args.per_player_daily_bytes < 65536
            or min(args.connections, args.per_ip, args.requests_per_minute) < 1):
        parser.error("Invalid serve settings; TLS certificate and a ticket key file are required")
    try:
        ticket_key = load_ticket_key(args.ticket_key_file)
    except (OSError, UnicodeError, ValueError) as failure:
        parser.error(str(failure))
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.minimum_version = ssl.TLSVersion.TLSv1_2
    tls.load_cert_chain(args.cert, args.key)
    server = Server((args.bind, args.port), Handler, args.connections, args.per_ip)
    server.mirror = mirror
    server.max_age = max(3600, args.interval * 3)
    server.tls = tls
    server.ticket_key = ticket_key
    server.limits = Limits(args.root / "traffic.json", args.bytes_per_second,
                           args.daily_bytes, args.requests_per_minute,
                           args.per_player_daily_bytes)
    reject_path = args.reject_log_file
    if reject_path is None:
        reject_path = (
            args.log_file.with_name(args.log_file.stem + "-rejected")
            if args.log_file is not None else args.root / "mirror-rejected")
    server.reject_audit = RejectionAudit(reject_path)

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
            server.reject_audit.prune()

    threading.Thread(target=record_traffic, name="traffic-log", daemon=True).start()
    logging.info("Serving HTTPS on %s:%s, path %s", args.bind, args.port, PREFIX)
    server.serve_forever()


if __name__ == "__main__":
    main()
