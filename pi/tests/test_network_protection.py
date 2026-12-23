"""FR-CLP-3, THR-3. Exercise real loopback servers and the camera adapter."""

import json
import sys
import threading
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

from conftest import TOKEN
from test_ble_service import fixture, unlock, write

from rtdms_pi.ble.uuids import Char
from rtdms_pi.config import RuntimeConfig
from rtdms_pi.http_debug import DebugServer
from rtdms_pi.incidents.http_server import serve
from rtdms_pi.incidents.store import IncidentStore
from rtdms_pi.pairing import provision
from rtdms_pi.sources import StreamPipelineSource

HOST = "127.0.0.1"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
ITEM = fixture("incident_item")
PREFIX = f"/incidents/{ITEM['id']}"


def request(port, path, headers=None):
    method, url = path.split()
    conn = HTTPConnection(HOST, port, timeout=3)
    try:
        conn.request(method, url, headers=headers or {})
        response = conn.getresponse()
        return response.status, response.headers, response.read()
    finally:
        conn.close()


def test_all_http_routes_401_and_live_revocation(tmp_path, service, owner, monkeypatch, caplog):
    send_more = threading.Event()

    class Camera(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"one")
            if self.path == "/stream.mjpg":
                send_more.wait(3)
                self.wfile.write(b"two")

        do_POST = do_GET

    class Shared:
        cond = threading.Condition()

    config = RuntimeConfig(host=HOST, http_port=0, stream_port=1)
    monkeypatch.setitem(
        sys.modules,
        "stream",
        SimpleNamespace(
            Shared=Shared,
            parse_args=lambda args: None,
            make_handler=lambda shared: Camera,
            DualStackServer=lambda addr, handler: ThreadingHTTPServer((HOST, 0), handler),
            pipeline_loop=lambda args, shared: None,
        ),
    )
    source = StreamPipelineSource(config)
    source.owner = owner
    source.start(lambda frame: None)
    camera = source._server.server_port
    debug = DebugServer(service.state, service.player, config, owner)
    debug.start()
    incidents = serve(HOST, 0, IncidentStore(tmp_path / "incidents"), service.incidents, owner)
    routes = {
        debug.port: [
            "GET /alert",
            "GET /status",
            "GET /physio",
            "GET /health",
            "POST /vehicle",
            "POST /test_alert",
        ],
        incidents.port: [
            "GET /incidents",
            "POST /incident",
            *(f"GET {PREFIX}/{name}" for name in ("clip.mp4", "meta.json", "data.jsonl")),
        ],
        camera: ["GET /", "GET /index.html", "GET /stream.mjpg", "GET /status", "POST /calibrate"],
    }
    stream = HTTPConnection(HOST, camera, timeout=3)
    try:
        for port, paths in routes.items():
            for path in paths:
                assert request(port, path)[0] == 401
                assert request(port, path + "?token=" + TOKEN)[0] == 401
                assert request(port, path, {"Authorization": "Bearer invalid"})[0] == 401
        assert request(debug.port, "POST /vehicle", AUTH)[0] == 404
        assert request(camera, "GET /status", AUTH)[0] == 200
        stream.request("GET", "/stream.mjpg", headers=AUTH)
        response = stream.getresponse()
        assert response.read(3) == b"one"
        unlock(service)
        write(service, Char.COMMAND, {"cmd": "forget_owner"})
        send_more.set()
        assert response.read() == b""
        for port, paths in routes.items():
            for path in paths:
                assert request(port, path, AUTH)[0] == 401
        owner.open_window()
        assert owner.claim(provision(tmp_path), "X" * 32) is None
        assert request(debug.port, "GET /alert", AUTH)[0] == 401
        assert TOKEN not in caplog.text
    finally:
        send_more.set()
        stream.close()
        source.stop()
        debug.stop()
        incidents.stop()


def test_range_resume_etag_size_and_expiry(tmp_path, service, owner):
    store = IncidentStore(tmp_path / "incidents")
    folder = store.save_incident(ITEM["id"], ITEM, [])
    clip = folder / "clip.mp4"
    data = b"0123456789"
    clip.write_bytes(data)
    server = serve(HOST, 0, store, service.incidents, owner)
    path = f"GET {PREFIX}/clip.mp4"

    def get(**headers):
        return request(server.port, path, AUTH | headers)

    try:
        listing = json.loads(request(server.port, "GET /incidents", AUTH)[2])
        assert listing == [dict(ITEM, size_bytes=len(data))]
        status, headers, body = get(Range="bytes=0-2")
        assert status == 206 and body == data[:3]
        assert headers["Accept-Ranges"] == "bytes"
        assert headers["Content-Range"] == "bytes 0-2/10"
        tag = headers["ETag"]
        assert tag.startswith('"') and tag.endswith('"')
        resume = {"Range": "bytes=3-", "If-Range": tag}
        status, headers, body = get(**resume)
        assert status == 206 and body == data[3:] and headers["ETag"] == tag
        assert get(Range="bytes=-2")[2] == data[-2:]
        assert get(Range="bytes=8-99")[2] == data[-2:]
        for spec in ("bytes=10-", "bytes=4-2", "bytes=-0", "bytes=1-2,4-6", "bytes=+2-"):
            status, headers, body = get(Range=spec)
            assert status == 416 and headers["Content-Range"] == "bytes */10"
            assert headers["ETag"] == tag and not body
        assert get(**{"Range": "bytes=3-", "If-Range": "W/" + tag})[0] == 200
        clip.write_bytes(data[::-1])
        status, headers, body = get(**resume)
        assert status == 200 and headers["ETag"] != tag and body == data[::-1]
    finally:
        server.stop()


def test_mixed_case_duplicate_range_returns_416(tmp_path, service, owner):
    store = IncidentStore(tmp_path / "incidents")
    folder = store.save_incident(ITEM["id"], ITEM, [])
    (folder / "clip.mp4").write_bytes(b"0123456789")
    server = serve(HOST, 0, store, service.incidents, owner)
    try:
        for condition in ({}, {"If-Range": '"stale"'}):
            status, headers, body = request(
                server.port, f"GET {PREFIX}/clip.mp4",
                AUTH | {"Range": "bytes=0-1", "rAnGe": "bytes=2-3"} | condition,
            )
            assert status == 416 and headers["Content-Range"] == "bytes */10" and not body
    finally:
        server.stop()
