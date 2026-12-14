"""Check one raw rectangle over RFB 3.8, the protocol used by VNC."""

import socket
import struct
import sys
import time


def connect(path, width, height):
    sock = socket.socket(socket.AF_UNIX)
    sock.settimeout(5)
    sock.connect(str(path))

    def receive(size):
        data = bytearray()
        while len(data) < size:
            chunk = sock.recv(size - len(data))
            if not chunk:
                raise EOFError(f"Expected {size} bytes, received {len(data)}")
            data.extend(chunk)
        return data

    version = receive(12)
    assert version == b"RFB 003.008\n", version
    sock.sendall(version)
    assert 1 in receive(receive(1)[0])
    sock.sendall(b"\x01")
    assert receive(4) == bytes(4)
    sock.sendall(b"\x01")
    w, h, bpp, length = struct.unpack(">HHB15xI", receive(24))
    assert (w, h) == (width, height), (w, h)
    assert length < 4096
    receive(length)
    sock.sendall(struct.pack(">BBHi", 2, 0, 1, 0))  # Raw encoding
    sock.sendall(struct.pack(">BBHHHH", 3, 0, 0, 0, w, h))
    message, count = struct.unpack(">BxH", receive(4))
    assert message == 0 and count > 0
    x, y, rw, rh, encoding = struct.unpack(">HHHHi", receive(12))
    assert encoding == 0 and 0 < rw <= w - x and 0 < rh <= h - y
    assert bpp in (8, 16, 32)
    remaining = rw * rh * (bpp // 8)
    while remaining:
        remaining -= len(receive(min(remaining, 65536)))
    print(f"Received {rw}x{rh} pixels from {w}x{h} at {path}", flush=True)
    return sock


if __name__ == "__main__":
    with connect(sys.argv[1], int(sys.argv[2]), int(sys.argv[3])):
        time.sleep(float(sys.argv[4]))
