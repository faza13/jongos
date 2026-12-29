"""Example single-process API adapter. Use only in throwaway local projects."""

import json
import os
import socket
import sqlite3
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path


class Handler(BaseHTTPRequestHandler):
    def reply(self, payload):
        body = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("X-Ork-Build", os.environ["ORK_BUILD"])
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/__ork":
            self.reply(
                {
                    "pid": os.getpid(),
                    "port": self.connection.getsockname()[1],
                    "build": os.environ["ORK_BUILD"] if "wrong" not in sys.argv else "wrong",
                    "nonce": os.environ["ORK_NONCE"],
                }
            )
        elif self.path == "/status" and self.server.profile.exists():
            time.sleep(0.01)
            self.reply({"result": Path("status.txt").read_text().strip()})
        else:
            self.send_error(403)

    def do_POST(self):
        name = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["name"]
        with sqlite3.connect(os.environ["ORK_DATABASE"]) as db:
            if (
                self.path == "/login"
                and db.execute("SELECT 1 FROM users WHERE name=?", (name,)).fetchone()
            ):
                self.server.profile.write_text(name)
                self.reply({"result": "Masuk"})
            else:
                self.send_error(403)


def main():
    cmd = sys.argv[1]
    if cmd in ("migrate", "seed"):
        with sqlite3.connect(os.environ["ORK_DATABASE"]) as db:
            if cmd == "migrate":
                db.execute("CREATE TABLE users(name TEXT PRIMARY KEY)")
            else:
                db.execute("INSERT INTO users VALUES('Rani')")
        return
    with HTTPServer(
        ("127.0.0.1", int(os.environ["ORK_PORT"])), Handler, bind_and_activate=False
    ) as server:
        server.socket.close()
        server.socket = socket.socket(fileno=int(os.environ["ORK_LISTEN_FD"]))
        server.profile = Path(os.environ["ORK_PROFILE"]) / "account"
        assert not server.profile.exists()
        if "delay" in sys.argv:
            time.sleep(0.3)
        if "hang" in sys.argv:
            server.profile.with_name("started").touch()
            time.sleep(60)
        server.serve_forever()


if __name__ == "__main__":
    main()
