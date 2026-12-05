from __future__ import annotations

import asyncio
import os
import socket
import threading

_DNS_PORT = 53
_A_RECORD = 1
_IN_CLASS = 1


def advertised_ip() -> str | None:
    """LAN address vintage computers should be told to connect to."""
    configured = os.getenv("GATEWAY_IP", "").strip()
    if configured:
        try:
            socket.inet_aton(configured)
        except OSError:
            print(f"GATEWAY_IP is not an IPv4 address: {configured}")
            return None
        return configured

    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("192.0.2.1", 80))
        ip = probe.getsockname()[0]
    except OSError:
        return None
    finally:
        probe.close()

    if ip.startswith("127."):
        return None
    return ip


def dns_response(packet: bytes, address: bytes) -> bytes | None:
    """Answer every name with this machine's address.

    Pointing the vintage computer's DNS at
    this response sends all of those names here.
    """
    question = _question(packet)
    if question is None:
        return None

    flags, qtype, qclass, question_bytes = question
    opcode = (flags >> 11) & 0x0F
    if opcode != 0:
        return None

    rd = (flags >> 8) & 0x01
    out_flags = 0x8000 | 0x0400 | (rd << 8) | 0x0080
    header = bytearray(packet[:2])
    header += out_flags.to_bytes(2, "big")
    header += (1).to_bytes(2, "big")

    if qtype != _A_RECORD or qclass != _IN_CLASS or len(address) != 4:
        header += b"\x00\x00\x00\x00\x00\x00"
        return bytes(header) + question_bytes

    header += (1).to_bytes(2, "big")
    header += b"\x00\x00\x00\x00"
    answer = (
        b"\xc0\x0c"
        + _A_RECORD.to_bytes(2, "big")
        + _IN_CLASS.to_bytes(2, "big")
        + (60).to_bytes(4, "big")
        + (4).to_bytes(2, "big")
        + address
    )
    return bytes(header) + question_bytes + answer


def start_dns() -> None:
    if os.getenv("GATEWAY_DNS", "1").strip() == "0":
        return

    ip = advertised_ip()
    if ip is None:
        print(
            "DNS is not running. Set GATEWAY_IP to this machine's LAN address "
            "so a vintage computer can use it as its DNS server."
        )
        return

    port = _dns_port()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("0.0.0.0", port))
    except OSError as err:
        sock.close()
        print(
            f"DNS is not listening on UDP port {port} ({err}). "
            "A vintage computer uses that port when its DNS server is this machine."
        )
        return

    address = socket.inet_aton(ip)

    def serve() -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(
            loop.create_datagram_endpoint(lambda: _Sinkhole(address), sock=sock)
        )
        print(f"DNS is sending every name to {ip}")
        loop.run_forever()

    threading.Thread(target=serve, name="retronet-dns", daemon=True).start()


def _dns_port() -> int:
    raw = os.getenv("GATEWAY_DNS_PORT", str(_DNS_PORT)).strip()
    if raw.isdigit():
        return int(raw)
    return _DNS_PORT


def _question(packet: bytes) -> tuple[int, int, int, bytes] | None:
    if len(packet) < 12:
        return None

    flags = int.from_bytes(packet[2:4], "big")
    if flags & 0x8000:
        return None
    if int.from_bytes(packet[4:6], "big") < 1:
        return None

    offset = 12
    while offset < len(packet):
        length = packet[offset]
        if length == 0:
            offset += 1
            break
        if length & 0xC0:
            offset += 2
            break
        offset += 1 + length
        if offset > len(packet):
            return None
    else:
        return None

    if offset + 4 > len(packet):
        return None

    qtype = int.from_bytes(packet[offset : offset + 2], "big")
    qclass = int.from_bytes(packet[offset + 2 : offset + 4], "big")
    return flags, qtype, qclass, packet[12 : offset + 4]


class _Sinkhole(asyncio.DatagramProtocol):
    def __init__(self, address: bytes) -> None:
        self._address = address
        self.transport: asyncio.DatagramTransport | None = None

    def connection_made(self, transport: asyncio.DatagramTransport) -> None:
        self.transport = transport

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        if self.transport is None:
            return
        reply = dns_response(data, self._address)
        if reply is None:
            return
        self.transport.sendto(reply, addr)
