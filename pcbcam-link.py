#!/usr/bin/env python3
"""PCB CAM Link - lets the PCB CAM page talk to a Pocket NC.

The Pocket NC only accepts control connections from pages it serves itself.
This small program runs on your computer, opens PCB CAM at
http://localhost:8642 and passes the page's messages on to the machine
(ws://<machine>:8000/websocket/), presenting them as the machine's own page.

Use:  put this file next to PCB-CAM.html and run it (double-click, or
      "python3 pcbcam-link.py"). Your browser opens PCB CAM.
Needs: Python 3.7 or newer. Nothing else to install.
Stop:  close this window or press Ctrl+C.

It listens only on this computer (127.0.0.1) and only passes messages to
the machine address the page asks for.
"""
import base64, hashlib, json, os, re, socket, sys, threading, urllib.request, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

PORT = 8642
VERSION = "2"
HERE = os.path.dirname(os.path.abspath(__file__))
GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
HOST_RE = re.compile(r"^[A-Za-z0-9.\-]{1,253}$")
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css",
         ".json": "application/json", ".svg": "image/svg+xml", ".png": "image/png", ".md": "text/plain; charset=utf-8"}


def json_str(v):
    return json.dumps(v)


def start_page():
    for name in ("PCB-CAM.html", "index.html"):
        if os.path.isfile(os.path.join(HERE, name)):
            return name
    return None


def pipe(src, dst):
    try:
        while True:
            data = src.recv(65536)
            if not data:
                break
            dst.sendall(data)
    except OSError:
        pass
    finally:
        for s in (src, dst):
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


class Handler(BaseHTTPRequestHandler):
    server_version = "PCBCAMLink/" + VERSION

    def log_message(self, fmt, *args):
        pass  # quiet

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/link-info":
            body = ('{"pcbcamLink": %s}' % VERSION).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if url.path == "/machine-ui-scan":
            return self.ui_scan(parse_qs(url.query))
        if url.path == "/machine-check":
            return self.check(parse_qs(url.query))
        if url.path == "/machine" and self.headers.get("Upgrade", "").lower() == "websocket":
            return self.relay(parse_qs(url.query))
        self.serve_file(url.path)

    def serve_file(self, path):
        name = path.lstrip("/") or start_page()
        if not name:
            msg = b"<h1>PCB CAM Link</h1><p>Put PCB-CAM.html in the same folder as pcbcam-link.py and reload.</p>"
            self.send_response(404)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(msg)))
            self.end_headers()
            self.wfile.write(msg)
            return
        full = os.path.realpath(os.path.join(HERE, name))
        if not full.startswith(os.path.realpath(HERE) + os.sep) or not os.path.isfile(full):
            self.send_error(404)
            return
        with open(full, "rb") as f:
            body = f.read()
        self.send_response(200)
        self.send_header("Content-Type", TYPES.get(os.path.splitext(full)[1].lower(), "application/octet-stream"))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def check(self, q):
        # lets the page tell "machine not reachable" apart from "machine refused"
        host = (q.get("host") or ["192.168.7.2"])[0]
        port = int((q.get("port") or ["8000"])[0])
        ok, err = False, ""
        if HOST_RE.match(host):
            try:
                socket.create_connection((host, port), timeout=3).close()
                ok = True
            except OSError as e:
                err = str(e)
        else:
            err = "bad address"
        body = ('{"reachable": %s, "error": %s}' % ("true" if ok else "false", json_str(err))).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def ui_scan(self, q):
        # reads the machine's own interface (its web page and scripts) and lists the commands it sends,
        # so PCB CAM can be matched to this machine's software. Read only: nothing is sent to the machine.
        host = (q.get("host") or ["192.168.7.2"])[0]
        out = {"ok": False, "scripts": [], "commands": [], "snippets": [], "error": ""}
        if not HOST_RE.match(host):
            out["error"] = "bad address"
        else:
            def get(path):
                return urllib.request.urlopen("http://%s%s" % (host, path), timeout=10).read().decode("utf8", "replace")
            try:
                html = get("/")
                texts = [html]
                for src in re.findall(r'<script[^>]+src=["\']([^"\']+)["\']', html)[:20]:
                    if src.startswith("http"):
                        continue
                    path = src if src.startswith("/") else "/" + src
                    try:
                        texts.append(get(path))
                        out["scripts"].append(path)
                    except Exception as e:
                        out["scripts"].append(path + " (" + str(e) + ")")
                cmds, snips = set(), []
                for t in texts:
                    cmds.update(re.findall(r'["\']([a-z][a-z0-9_]*(?:_cmd|_async|_chunk|upload|_open|_file|_run)[a-z0-9_]*)["\']', t))
                # most telling first; skip the 3D library and the command list itself
                pats = [r"file_upload_finalize|fileUpload\.finalize|FINALIZE", r"checksum", r"md5|sha-?256|sha-?1\b|crypto\.subtle|crc32",
                        r"readAs(?:Text|ArrayBuffer|DataURL|BinaryString)", r"file_upload_chunk|file_upload_init", r"program_open_cmd|cycle_start_cmd"]
                for pat in pats:
                    count = 0
                    for t in texts:
                        for m in re.finditer(pat, t, re.I):
                            sn = t[max(0, m.start() - 260): m.start() + 380].replace("\n", " ")
                            if "THREE" in sn or "WebGL" in sn or "paramTypes" in sn or any(sn[240:320] in x for x in snips):
                                continue
                            snips.append(sn)
                            count += 1
                            if count >= 6:
                                break
                        if count >= 6:
                            break
                out["commands"] = sorted(cmds)
                out["snippets"] = snips
                out["ok"] = True
            except Exception as e:
                out["error"] = str(e)
        body = json.dumps(out).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def relay(self, q):
        host = (q.get("host") or ["192.168.7.2"])[0]
        port = int((q.get("port") or ["8000"])[0])
        key = self.headers.get("Sec-WebSocket-Key")
        if not HOST_RE.match(host) or not key or not (1 <= port <= 65535):
            self.send_error(400)
            return
        # 1. open the connection to the machine, as the machine's own page would
        try:
            up = socket.create_connection((host, port), timeout=5)
        except OSError as e:
            self.send_error(502, "Cannot reach the machine at %s:%d (%s)" % (host, port, e))
            return
        ukey = base64.b64encode(os.urandom(16)).decode()
        req = ("GET /websocket/ HTTP/1.1\r\nHost: %s:%d\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
               "Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Protocol: linuxcnc\r\n"
               "Origin: http://%s\r\n\r\n") % (host, port, ukey, host)
        up.sendall(req.encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = up.recv(4096)
            if not chunk:
                break
            buf += chunk
            if len(buf) > 65536:
                break
        head, _, rest = buf.partition(b"\r\n\r\n")
        if not head.startswith(b"HTTP/1.1 101"):
            up.close()
            status = head.split(b"\r\n", 1)[0].decode(errors="replace") or "no reply"
            self.send_error(502, "The machine refused the connection: " + status)
            return
        up.settimeout(None)
        # 2. accept the page's connection
        accept = base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()
        lines = ["HTTP/1.1 101 Switching Protocols", "Upgrade: websocket", "Connection: Upgrade", "Sec-WebSocket-Accept: " + accept]
        if "linuxcnc" in self.headers.get("Sec-WebSocket-Protocol", ""):
            lines.append("Sec-WebSocket-Protocol: linuxcnc")
        self.wfile.write(("\r\n".join(lines) + "\r\n\r\n").encode())
        self.wfile.flush()
        down = self.connection
        if rest:
            down.sendall(rest)
        print("Connected to the machine at %s:%d" % (host, port))
        # 3. pass the frames through unchanged in both directions
        t = threading.Thread(target=pipe, args=(up, down), daemon=True)
        t.start()
        pipe(down, up)
        t.join(2)
        print("Machine connection closed")
        self.close_connection = True


def main():
    port = PORT
    if len(sys.argv) > 1 and sys.argv[1].isdigit():
        port = int(sys.argv[1])
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    except OSError:
        print("Port %d is busy: PCB CAM Link may already be running. Opening the browser." % port)
        webbrowser.open("http://localhost:%d/" % port)
        return
    srv.daemon_threads = True
    url = "http://localhost:%d/" % port
    page = start_page()
    print("PCB CAM Link is running at " + url)
    if not page:
        print("Warning: PCB-CAM.html is not in this folder: " + HERE)
    print("Keep this window open while you use the machine link. Ctrl+C to stop.")
    if "--no-browser" not in sys.argv:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
