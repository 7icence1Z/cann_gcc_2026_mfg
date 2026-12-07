"""Minimal HTTP exec agent for the DevLab container.

Reached through the platform port proxy:
    https://online-sz01.hicomputing.huawei.com/proxy/<port>/<path>?serverId=...

Auth: every request must carry `X-Tok: <TOKEN>` (the platform proxy additionally requires
the console `sessionId` cookie + `serverId` query, so this is defence in depth).

Endpoints
    GET  /ping                       -> {"ok":true,"host":...}
    GET  /sh?cmd=...&timeout=...     -> {"rc","out","err"}
    POST /run   {"cmd","cwd","timeout"}
    POST /put   {"path","b64"}
    GET  /get?path=...               -> {"b64","bytes"}
    GET  /ls?path=...                -> {"entries":[...]}

Run:  python3 /tmp/devlab_agent.py <port>
"""
import base64
import json
import os
import socket
import subprocess
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TOKEN = "4ae7e82805d1041313df732d68c39ad8"
DEFAULT_CWD = "/workspace"
OUT_CAP = 400_000


def run_shell(cmd, cwd=None, timeout=600):
    wd = cwd or DEFAULT_CWD
    if not os.path.isdir(wd):
        wd = os.getcwd()
    try:
        p = subprocess.run(
            cmd,
            shell=True,
            cwd=wd,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
        )
        return {
            "rc": p.returncode,
            "out": (p.stdout or "")[-OUT_CAP:],
            "err": (p.stderr or "")[-OUT_CAP:],
        }
    except subprocess.TimeoutExpired:
        return {"rc": -1, "out": "", "err": "timeout after %ss" % timeout}
    except Exception as exc:  # noqa: BLE001
        return {"rc": -2, "out": "", "err": "%s: %s" % (type(exc).__name__, exc)}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "devlab-agent"

    def log_message(self, *args):  # silence stderr noise
        pass

    def _send(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8", "replace")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except Exception:  # noqa: BLE001
            pass

    def _auth(self):
        if self.headers.get("X-Tok") == TOKEN:
            return True
        self._send(401, {"err": "bad token"})
        return False

    def _query(self):
        return urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)

    # ---------------- GET ----------------
    def do_GET(self):
        if not self._auth():
            return
        path = urllib.parse.urlparse(self.path).path
        q = self._query()
        if path == "/ping":
            return self._send(200, {"ok": True, "host": socket.gethostname(), "cwd": os.getcwd()})
        if path == "/sh":
            cmd = q.get("cmd", ["true"])[0]
            to = int(q.get("timeout", ["600"])[0])
            return self._send(200, run_shell(cmd, q.get("cwd", [None])[0], to))
        if path == "/get":
            target = q.get("path", [""])[0]
            try:
                data = open(target, "rb").read()
            except Exception as exc:  # noqa: BLE001
                return self._send(200, {"err": str(exc)})
            return self._send(200, {"b64": base64.b64encode(data).decode(), "bytes": len(data)})
        if path == "/ls":
            target = q.get("path", [DEFAULT_CWD])[0]
            try:
                names = sorted(os.listdir(target))[:2000]
            except Exception as exc:  # noqa: BLE001
                return self._send(200, {"err": str(exc)})
            return self._send(200, {"entries": names})
        return self._send(404, {"err": "no route", "path": path})

    # ---------------- POST ----------------
    def do_POST(self):
        if not self._auth():
            return
        path = urllib.parse.urlparse(self.path).path
        try:
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n) or b"{}")
        except Exception as exc:  # noqa: BLE001
            return self._send(200, {"rc": -3, "err": "bad json: %s" % exc})
        if path == "/run":
            return self._send(
                200,
                run_shell(
                    body.get("cmd", "true"),
                    body.get("cwd"),
                    int(body.get("timeout", 600)),
                ),
            )
        if path == "/put":
            try:
                target = body["path"]
                parent = os.path.dirname(target)
                if parent:
                    os.makedirs(parent, exist_ok=True)
                raw = base64.b64decode(body["b64"])
                with open(target, "wb") as fh:
                    fh.write(raw)
                return self._send(200, {"ok": True, "bytes": len(raw), "path": target})
            except Exception as exc:  # noqa: BLE001
                return self._send(200, {"err": str(exc)})
        return self._send(404, {"err": "no route", "path": path})


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 9502
    if os.path.isdir(DEFAULT_CWD):
        os.chdir(DEFAULT_CWD)
    srv = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    srv.daemon_threads = True
    print("devlab-agent listening on 0.0.0.0:%d (cwd=%s)" % (port, os.getcwd()), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
