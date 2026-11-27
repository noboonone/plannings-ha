"""Client WebSocket minimal (RFC 6455) pour l'API HA `input_boolean/*`.

Aucune dépendance : l'image est python:alpine sans websocket-client, et les
helpers HA ne sont créables/supprimables que par WebSocket (les config entries
`input_boolean` n'existent plus depuis 2026.x).
"""
import base64, json, os, socket, ssl, struct, urllib.parse


class WSError(RuntimeError):
    pass


class WS:
    def __init__(self, url, token, timeout=15):
        self.url = url
        self.token = token
        self.timeout = timeout
        self.sock = None
        self.buf = b""
        self.next_id = 0

    # ---------- cycle de vie ----------
    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        try:
            if self.sock:
                self._send(0x8, b"")
                self.sock.close()
        except Exception:
            pass
        self.sock = None

    def connect(self):
        u = urllib.parse.urlparse(self.url)
        host = u.hostname or "localhost"
        port = u.port or (443 if u.scheme == "wss" else 80)
        path = (u.path or "/") + (("?" + u.query) if u.query else "")
        sock = socket.create_connection((host, port), timeout=self.timeout)
        if u.scheme == "wss":
            sock = ssl.create_default_context().wrap_socket(sock, server_hostname=host)
        key = base64.b64encode(os.urandom(16)).decode()
        req = ("GET %s HTTP/1.1\r\nHost: %s\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
               "Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n") % (path, host, key)
        sock.sendall(req.encode())
        data = b""
        while b"\r\n\r\n" not in data:
            chunk = sock.recv(4096)
            if not chunk:
                raise WSError("le serveur a fermé pendant le handshake")
            data += chunk
        head, _, rest = data.partition(b"\r\n\r\n")
        status = head.split(b"\r\n")[0]
        if b" 101 " not in status:
            raise WSError("handshake refusé: %s" % status.decode("latin-1", "replace"))
        self.sock = sock
        self.buf = rest
        self._auth()

    def _auth(self):
        first = self._message()
        try:
            msg = json.loads(first)
        except Exception:
            raise WSError("réponse d'accueil illisible: %r" % first[:120])
        if msg.get("type") != "auth_required":
            raise WSError("accueil inattendu: %r" % msg.get("type"))
        self._send(0x1, json.dumps({"type": "auth", "access_token": self.token}).encode())
        reply = json.loads(self._message())
        if reply.get("type") != "auth_ok":
            raise WSError("authentification refusée: %s" % reply.get("message"))

    # ---------- trames ----------
    def _recv_exact(self, n):
        sock = self.sock
        if sock is None:
            raise WSError("connexion non ouverte")
        while len(self.buf) < n:
            chunk = sock.recv(4096)
            if not chunk:
                raise WSError("connexion fermée par HA")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def _read_frame(self):
        h = self._recv_exact(2)
        fin = bool(h[0] & 0x80)
        op = h[0] & 0x0F
        masked = bool(h[1] & 0x80)
        ln = h[1] & 0x7F
        if ln == 126:
            ln = struct.unpack(">H", self._recv_exact(2))[0]
        elif ln == 127:
            ln = struct.unpack(">Q", self._recv_exact(8))[0]
        mask = self._recv_exact(4) if masked else None
        payload = self._recv_exact(ln) if ln else b""
        if mask:
            payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        return fin, op, payload

    def _send(self, op, data):
        head = bytearray([0x80 | op])
        ln = len(data)
        mask = os.urandom(4)
        if ln < 126:
            head.append(0x80 | ln)
        elif ln < 65536:
            head.append(0x80 | 126)
            head += struct.pack(">H", ln)
        else:
            head.append(0x80 | 127)
            head += struct.pack(">Q", ln)
        head += mask
        sock = self.sock
        if sock is None:
            raise WSError("connexion non ouverte")
        sock.sendall(bytes(head) + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def _message(self):
        chunks = []
        while True:
            fin, op, payload = self._read_frame()
            if op == 0x9:                      # ping -> pong
                self._send(0xA, payload)
                continue
            if op == 0xA:
                continue
            if op == 0x8:
                raise WSError("HA a fermé la connexion")
            if op in (0x0, 0x1, 0x2):
                chunks.append(payload)
                if fin:
                    break
        return b"".join(chunks).decode("utf-8", "replace")

    # ---------- commandes ----------
    def call(self, type_, **kw):
        self.next_id += 1
        mid = self.next_id
        msg = {"id": mid, "type": type_}
        msg.update(kw)
        self._send(0x1, json.dumps(msg).encode())
        while True:
            raw = self._message()
            try:
                reply = json.loads(raw)
            except Exception:
                continue
            if reply.get("id") != mid:
                continue
            if not reply.get("success"):
                err = reply.get("error") or {}
                if isinstance(err, dict):
                    raise WSError("%s: %s" % (type_, err.get("message") or err.get("code") or err))
                raise WSError("%s: %s" % (type_, err))
            return reply.get("result")
