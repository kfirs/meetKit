"""Synthetic Android/backend transport contract: actual loopback HTTP with a dropped reply.

The test client mirrors UploadJob's receipt-journal ordering; it is NOT Android,
Java, JobScheduler, TLS, a real device, a microphone or an agent wake-up test.
The fault gateway can only forward the fixture's explicit write paths to its
fixed loopback backend. No live credentials, network services or media are used.
"""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from unittest.mock import patch
from uuid import UUID, uuid4
import io
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
import unittest

import httpx
from PIL import Image, ImageDraw
from backend.worker import process_one

ACCEPTED = {"queued", "processing", "ready", "processing_failed"}


def token_hash(value):
    return sha256(value.encode()).hexdigest()


def item(iid, kind, mime, suffix, data, timestamp):
    return {"id": iid, "kind": kind, "captured_at": timestamp,
            "filename": iid + suffix, "mime": mime,
            "size_bytes": len(data), "sha256": sha256(data).hexdigest()}


class LocalFaultGateway(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, backend_url, allowed, drop_target):
        self.backend_url = backend_url
        self.allowed = set(allowed)
        self.drop_target = drop_target
        self.events = []
        self.dropped = False
        super().__init__(("127.0.0.1", 0), LocalFaultHandler)


class LocalFaultHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def log_message(self, *_):
        pass

    def do_POST(self):
        self.forward()

    def do_PUT(self):
        self.forward()

    def forward(self):
        key = (self.command, self.path)
        if key not in self.server.allowed:
            self.send_error(404)
            return
        length = int(self.headers.get("Content-Length", "0"))
        if not 0 <= length <= 1024 * 1024:
            self.send_error(413)
            return
        body = self.rfile.read(length)
        headers = {name: self.headers[name] for name in ("Authorization", "Content-Type")
                   if name in self.headers}
        # The backend address is fixed at fixture setup; never use caller URLs.
        with httpx.Client(base_url=self.server.backend_url, trust_env=False,
                          follow_redirects=False, timeout=15) as client:
            response = client.request(self.command, self.path, headers=headers, content=body)
        try:
            receipt = response.json()
        except ValueError:
            receipt = {}
        self.server.events.append((key, response.status_code, receipt))
        if key == self.server.drop_target and not self.server.dropped and response.is_success:
            # Upstream already sent its successful receipt. Drop the HTTP reply
            # before a single response byte can reach the synthetic client.
            self.server.dropped = True
            self.close_connection = True
            self.connection.shutdown(socket.SHUT_RDWR)
            return
        self.send_response(response.status_code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(response.content)))
        self.end_headers()
        self.wfile.write(response.content)


class ReceiptClient:
    """Test double of local upload checkpoints, not a production Android client."""

    def __init__(self, url, document, media, journal, writer):
        self.url = url
        self.document = document
        self.media = media
        self.journal = journal
        self.writer = writer
        self.checkpoints = json.loads(journal.read_text()) if journal.exists() else {
            "manifest_accepted": False, "accepted_items": [], "delivery": "pending",
        }

    def save(self):
        tmp = self.journal.with_suffix(".new")
        with tmp.open("w", encoding="utf-8") as f:
            json.dump(self.checkpoints, f, sort_keys=True)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.journal)

    def transfer(self):
        mid = self.document["meeting_id"]
        path = "/v1/meetings/" + mid
        remote = "uploading"
        with httpx.Client(base_url=self.url, trust_env=False, follow_redirects=False,
                          headers={"Authorization": "Bearer " + self.writer}, timeout=15) as client:
            if not self.checkpoints["manifest_accepted"]:
                response = client.post("/v1/meetings", json=self.document)
                response.raise_for_status()
                receipt = response.json()
                if receipt["meeting_id"] != mid:
                    raise RuntimeError("wrong receipt")
                remote = receipt["state"]
                if remote != "uploading" and remote not in ACCEPTED:
                    raise RuntimeError("unexpected manifest receipt")
                self.checkpoints["manifest_accepted"] = True
                self.save()
            if remote == "uploading":
                for entry in self.document["items"]:
                    iid = entry["id"]
                    if "filename" not in entry or iid in self.checkpoints["accepted_items"]:
                        continue
                    response = client.put(path + "/items/" + iid, content=self.media[iid],
                                          headers={"Content-Type": entry["mime"]})
                    response.raise_for_status()
                    if response.json().get("stored") is not True:
                        raise RuntimeError("wrong item receipt")
                    self.checkpoints["accepted_items"].append(iid)
                    self.save()
                response = client.post(path + "/complete")
                response.raise_for_status()
                receipt = response.json()
                if receipt["meeting_id"] != mid:
                    raise RuntimeError("wrong completion receipt")
                remote = receipt["state"]
        if remote not in ACCEPTED:
            raise RuntimeError("unexpected completion receipt")
        self.checkpoints["delivery"] = "uploaded (server accepted: " + remote + ")"
        self.save()
        return remote


@contextmanager
def loopback_backend(env):
    # Bind a socket first and pass its inherited fd; no port-probing race.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen(32)
        port = sock.getsockname()[1]
        origin = "http://127.0.0.1:" + str(port)
        with subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.api:app",
                               "--fd", str(sock.fileno()), "--no-access-log", "--log-level", "warning"],
                              pass_fds=(sock.fileno(),), env=env, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL) as server:
            try:
                for _ in range(100):
                    if server.poll() is not None:
                        raise RuntimeError("local backend exited before ready")
                    try:
                        if httpx.get(origin + "/health", trust_env=False, timeout=.3).status_code == 200:
                            break
                    except httpx.HTTPError:
                        time.sleep(.05)
                else:
                    raise RuntimeError("local backend not ready")
                yield origin
            finally:
                server.terminate()
                try:
                    server.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=5)


@contextmanager
def fault_gateway(origin, allowed, drop_target):
    server = LocalFaultGateway(origin, allowed, drop_target)
    worker = Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        yield server, "http://127.0.0.1:" + str(server.server_port)
    finally:
        server.shutdown()
        worker.join(timeout=5)
        server.server_close()


def fixture(folder):
    # Android-shaped AAC/M4A and JPEG, entirely generated in the test.
    audio_path = folder / "synthetic.m4a"
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "lavfi",
                    "-i", "sine=frequency=440:duration=0.3", "-c:a", "aac",
                    "-movflags", "+faststart", str(audio_path)],
                   check=True, timeout=15)
    photo = io.BytesIO()
    picture = Image.new("RGB", (120, 80), "white")
    ImageDraw.Draw(picture).rectangle((5, 5, 85, 55), outline="orange")
    picture.save(photo, format="JPEG", quality=85)
    aid, pid, mid = (str(uuid4()) for _ in range(3))
    media = {aid: audio_path.read_bytes(), pid: photo.getvalue()}
    now = datetime.now(timezone.utc)
    doc = {"meeting_id": mid, "title": "Synthetic lost receipt", "consent": True,
           "started_at": now.isoformat(), "ended_at": (now + timedelta(seconds=5)).isoformat(),
           "items": [item(aid, "audio", "audio/mp4", ".m4a", media[aid], now.isoformat()),
                     item(pid, "photo", "image/jpeg", ".jpg", media[pid], now.isoformat())]}
    return doc, media


def fake_speech(*_):
    return [{"start_seconds": 0, "end_seconds": .3, "text": "Fictional audio"}]


def fake_ocr(*_):
    return "Fictional whiteboard"


def fake_summary(_):
    return {"overview": "Synthetic report", "actions": [], "decisions": [],
            "open_questions": [], "uncertainty": []}


class LostReceiptTests(unittest.TestCase):
    def journey(self, point, processing_fails=False):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            store = root / "backend"
            store.mkdir()
            journal = root / "client.json"
            doc, media = fixture(root)
            mid = doc["meeting_id"]
            path = "/v1/meetings/" + mid
            audio, photo = media
            manifest_key = ("POST", "/v1/meetings")
            audio_key = ("PUT", path + "/items/" + audio)
            photo_key = ("PUT", path + "/items/" + photo)
            complete_key = ("POST", path + "/complete")
            allowed = [manifest_key, audio_key, photo_key, complete_key]
            target = {"manifest": manifest_key, "audio": audio_key,
                      "photo": photo_key, "completion": complete_key}[point]
            writer, reader = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
            env = {k: v for k, v in os.environ.items() if not k.startswith("MEETKIT_")}
            env.update({"MEETKIT_STORE": str(store),
                        "MEETKIT_WRITER_SHA256": token_hash(writer),
                        "MEETKIT_DEFAULT_AGENT_SHA256": token_hash(reader),
                        "MEETKIT_READER_GRANTS": str(store / "grants.json"),
                        "MEETKIT_NOTIFY_EMAIL": "", "NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1"})
            with loopback_backend(env) as origin, fault_gateway(origin, allowed, target) as (gateway, url):
                initial = ReceiptClient(url, doc, media, journal, writer)
                with self.assertRaises(httpx.TransportError):
                    initial.transfer()
                self.assertTrue(gateway.dropped)
                # Reconstruct a fresh client from the last committed local journal.
                after = ReceiptClient(url, doc, media, journal, writer)
                if point == "manifest":
                    self.assertFalse(after.checkpoints["manifest_accepted"])
                elif point in {"audio", "photo"}:
                    missing = audio if point == "audio" else photo
                    self.assertNotIn(missing, after.checkpoints["accepted_items"])
                    self.assertTrue((store / mid / "verified" / missing).is_file())
                else:
                    self.assertEqual(set(after.checkpoints["accepted_items"]), set(media))
                    self.assertEqual(json.loads((store / mid / "state.json").read_text())["state"], "queued")
                self.assertEqual(after.checkpoints["delivery"], "pending")

                failed_calls = []
                if processing_fails:
                    self.assertEqual(point, "completion")
                    def failed(_):
                        failed_calls.append("attempt")
                        raise RuntimeError("injected local processing failure")
                    with patch.dict(os.environ, env, clear=True), self.assertRaisesRegex(RuntimeError, "injected"):
                        process_one(UUID(mid), fake_speech, fake_ocr, failed)

                self.assertEqual(after.transfer(), "processing_failed" if processing_fails else "queued")
                final = ReceiptClient(url, doc, media, journal, writer)
                self.assertEqual(set(final.checkpoints["accepted_items"]), set(media))
                self.assertEqual(len(final.checkpoints["accepted_items"]), len(media))
                self.assertEqual(final.checkpoints["delivery"],
                                 "uploaded (server accepted: " +
                                 ("processing_failed)" if processing_fails else "queued)"))
                for key in allowed:
                    events = [event for event in gateway.events if event[0] == key]
                    self.assertEqual(len(events), 2 if key == target else 1, events)
                    self.assertTrue(all(200 <= event[1] < 300 for event in events))
                    if key in {audio_key, photo_key} and key == target:
                        self.assertTrue(events[-1][2]["idempotent"])

                self.assertEqual({p.name for p in (store / mid / "objects").iterdir()}, set(media))
                self.assertEqual({p.name for p in (store / mid / "verified").iterdir()}, set(media))
                for iid, expected_bytes in media.items():
                    self.assertEqual((store / mid / "objects" / iid).read_bytes(), expected_bytes)
                self.assertEqual(json.loads((store / "grants.json").read_text()), {token_hash(reader): [mid]})
                self.assertFalse((store / mid / "report.json").exists())
                self.assertFalse((store / mid / "notification.json").exists())
                headers = {"Authorization": "Bearer " + reader}
                with httpx.Client(base_url=origin, headers=headers, trust_env=False, timeout=15) as read:
                    self.assertEqual(read.get(path + "/report").status_code, 409)
                    expected_state = "processing_failed" if processing_fails else "queued"
                    self.assertEqual(read.get(path).json()["status"]["state"], expected_state)
                    with patch.dict(os.environ, env, clear=True):
                        if processing_fails:
                            self.assertFalse(process_one(UUID(mid), fake_speech, fake_ocr, fake_summary))
                        else:
                            self.assertTrue(process_one(UUID(mid), fake_speech, fake_ocr, fake_summary))
                            ready = (store / mid / "notification.json").read_bytes()
                            self.assertFalse(process_one(UUID(mid), fake_speech, fake_ocr, fake_summary))
                            self.assertEqual((store / mid / "notification.json").read_bytes(), ready)
                    if processing_fails:
                        self.assertEqual(failed_calls, ["attempt"])
                        self.assertEqual(read.get(path + "/report").status_code, 409)
                        self.assertFalse((store / mid / "notification.json").exists())
                    else:
                        self.assertEqual(read.get(path + "/report").json()["summary"]["overview"], "Synthetic report")
                        self.assertEqual(read.get(path).json()["status"]["attempts"], 1)

    def test_manifest_reply_lost(self):
        self.journey("manifest")

    def test_aac_object_reply_lost(self):
        self.journey("audio")

    def test_jpeg_object_reply_lost(self):
        self.journey("photo")

    def test_completion_reply_lost(self):
        self.journey("completion")

    def test_processing_failed_after_accepted_completion(self):
        self.journey("completion", processing_fails=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
