#!/usr/bin/env python3
"""window_stays.py LOG -- a Wayland window that does not close when asked: one toplevel (app id spark-test-stays) drawn
in one plain color, every close it is asked written to LOG and left unanswered. For the force quit proof, where a window
must stay after a close; standard library only, as desk.py speaks the wire itself. It ends on a signal."""
import array
import os
import socket
import struct
import sys

WIDTH, HEIGHT = 480, 320


class Client:
    def __init__(self):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.connect(os.path.join(os.environ["XDG_RUNTIME_DIR"], os.environ["WAYLAND_DISPLAY"]))
        self.globals, self.buf = {}, b""

    def send(self, obj, opcode, payload=b"", fd=None):
        data = struct.pack("II", obj, ((len(payload) + 8) << 16) | opcode) + payload
        if fd is None:
            self.sock.sendall(data)
        else:
            self.sock.sendmsg([data], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", [fd]))])

    @staticmethod
    def string(text):
        raw = text.encode() + b"\0"
        return struct.pack("I", len(raw)) + raw + b"\0" * (-len(raw) % 4)

    def event(self):
        """-> (object, opcode, payload) of the next event"""
        while len(self.buf) < 8 or len(self.buf) < (struct.unpack("II", self.buf[:8])[1] >> 16):
            part = self.sock.recv(4096)
            if not part:
                raise SystemExit(0)
            self.buf += part
        obj, head = struct.unpack("II", self.buf[:8])
        size = head >> 16
        payload, self.buf = self.buf[8:size], self.buf[size:]
        return obj, head & 0xffff, payload

    def roundtrip(self, callback):
        self.send(1, 0, struct.pack("I", callback))   # wl_display.sync
        while True:
            obj, op, data = self.event()
            if obj == 2 and op == 0:   # wl_registry.global
                name, length = struct.unpack("II", data[:8])
                self.globals[data[8:8 + length - 1].decode()] = name
            elif obj == 1 and op == 0:
                raise SystemExit("wayland error: %r" % data)
            elif obj == callback:
                return

    def bind(self, interface, version, new_id):
        self.send(2, 0, struct.pack("I", self.globals[interface]) + self.string(interface) + struct.pack("II", version, new_id))


def main():
    log = sys.argv[1]
    c = Client()
    c.send(1, 1, struct.pack("I", 2))   # wl_display.get_registry -> 2
    c.roundtrip(3)
    c.bind("wl_compositor", 4, 4)
    c.bind("wl_shm", 1, 5)
    c.bind("xdg_wm_base", 1, 6)
    c.send(4, 0, struct.pack("I", 7))   # create_surface -> 7
    c.send(6, 2, struct.pack("II", 8, 7))   # get_xdg_surface -> 8
    c.send(8, 1, struct.pack("I", 9))   # get_toplevel -> 9
    c.send(9, 2, c.string("stays open"))   # set_title
    c.send(9, 3, c.string("spark-test-stays"))   # set_app_id
    c.send(7, 6)   # commit, no buffer: asks for the first configure
    size = WIDTH * HEIGHT * 4
    fd = os.memfd_create("stays")
    os.ftruncate(fd, size)
    os.write(fd, b"\x40\x40\xa0\xff" * (WIDTH * HEIGHT))   # one color, blue on its little end
    c.send(5, 0, struct.pack("Ii", 10, size), fd=fd)   # create_pool -> 10
    c.send(10, 0, struct.pack("IiiiiI", 11, 0, WIDTH, HEIGHT, WIDTH * 4, 1))   # create_buffer -> 11, xrgb8888
    drawn = False
    while True:
        obj, op, data = c.event()
        if obj == 6 and op == 0:   # xdg_wm_base.ping
            c.send(6, 3, data[:4])   # pong
        elif obj == 8 and op == 0:   # xdg_surface.configure
            c.send(8, 4, data[:4])   # ack_configure
            if not drawn:
                c.send(7, 1, struct.pack("Iii", 11, 0, 0))   # attach
                c.send(7, 2, struct.pack("iiii", 0, 0, WIDTH, HEIGHT))   # damage
                drawn = True
            c.send(7, 6)   # commit
        elif obj == 9 and op == 1:   # xdg_toplevel.close: written down, not done
            with open(log, "a") as out:
                out.write("asked to close\n")


if __name__ == "__main__":
    main()
