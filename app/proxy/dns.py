from __future__ import annotations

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
    port = _dns_port()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sees_destination = _request_destination(sock)
        sock.bind(("0.0.0.0", port))
    except OSError as err:
        sock.close()
        print(
            f"DNS is not listening on UDP port {port} ({err}). "
            "A vintage computer uses that port when its DNS server is this machine."
        )
        return

    # The address of the default route can be a second network the vintage
    # computer cannot reach.
    fallback = socket.inet_aton(ip) if ip is not None else None
    if not sees_destination and fallback is None:
        sock.close()
        print(
            "DNS is not running. Set GATEWAY_IP to this machine's LAN address "
            "so a vintage computer can use it as its DNS server."
        )
        return

    def serve() -> None:
        if sees_destination:
            print(
                f"DNS is answering on UDP port {port} with the address each query used."
            )
        else:
            print(f"DNS is sending every name to {ip}")
        while True:
            try:
                data, ancdata, _flags, addr = sock.recvmsg(4096, 256)
            except OSError:
                return
            target = _destination_address(ancdata) or fallback
            if target is None:
                continue
            reply = dns_response(data, target)
            if reply is None:
                continue
            try:
                sock.sendto(reply, addr)
            except OSError:
                continue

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


def _request_destination(sock: socket.socket) -> bool:
    options = []
    if hasattr(socket, "IP_PKTINFO"):
        options.append((socket.SOL_IP, socket.IP_PKTINFO))
    if hasattr(socket, "IP_RECVDSTADDR"):
        options.append((socket.IPPROTO_IP, socket.IP_RECVDSTADDR))
    for level, name in options:
        try:
            sock.setsockopt(level, name, 1)
            return True
        except OSError:
            continue
    return False


def _destination_address(ancdata: object) -> bytes | None:
    if not isinstance(ancdata, list | tuple):
        return None
    for item in ancdata:
        if not isinstance(item, tuple) or len(item) != 3:
            continue
        _level, kind, data = item
        if not isinstance(data, bytes):
            continue
        pktinfo = getattr(socket, "IP_PKTINFO", None)
        if kind == pktinfo and len(data) >= 12:
            # in_pktinfo: ifindex, local address, header destination.
            dest = data[8:12]
            local = data[4:8]
            chosen = dest if _routable(dest) else local
            if _routable(chosen):
                return chosen
        recvdst = getattr(socket, "IP_RECVDSTADDR", None)
        if kind == recvdst and len(data) >= 4 and _routable(data[:4]):
            return data[:4]
    return None


def _routable(address: bytes) -> bool:
    return address not in {b"\x00" * 4, b"\xff" * 4}
