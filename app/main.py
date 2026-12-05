from __future__ import annotations

import os
import socket

from aiohttp import web

from app.cache.database import initialize_database
from app.proxy.dns import start_dns
from app.proxy.server import create_app

initialize_database()


def _http_sockets() -> list[socket.socket]:
    raw = os.getenv("GATEWAY_PORTS", "80,8080")
    sockets: list[socket.socket] = []
    for part in raw.split(","):
        part = part.strip()
        if not part.isdigit():
            continue
        port = int(part)
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("0.0.0.0", port))
        except OSError as err:
            sock.close()
            print(f"Not listening on port {port} ({err}).")
            if port == 80:
                print(
                    "Port 80 is how a browser opens google.com after the hosts "
                    "file or DNS points that name at this machine."
                )
            continue
        sockets.append(sock)
    return sockets


def main() -> None:
    start_dns()
    sockets = _http_sockets()
    if not sockets:
        raise SystemExit("The gateway could not listen for HTTP.")
    web.run_app(create_app(), sock=sockets)


if __name__ == "__main__":
    main()
