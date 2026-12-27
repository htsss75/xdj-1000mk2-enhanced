#!/usr/bin/env python3
"""Drive the emulated XDJ-1000MK2 (work/cdj-nxs2-qemu) from scripts.

  deck.py start [idle|loaded]    boot headless; a saved point restores in seconds
  deck.py stop
  deck.py shot OUT.png           picture of the screen
  deck.py key B:M[:MS] ...       panel key, e.g. 0x14:0x04:300 (MASTER TEMPO)
  deck.py touch X Y [MS]         touch the screen
  deck.py peek ADDR [N]          N 32-bit words
  deck.py dump ADDR LEN OUT      memory to a file
  deck.py poke ADDR VALUE        write one 32-bit word
  deck.py load ADDR FILE         write a file into memory

Memory writes go through the gdb stub, which stops the machine for a moment.
Everything is emulator only; nothing here talks to a real player.
"""
import json
import os
import re
import socket
import struct
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EMU = os.path.join(ROOT, "work", "cdj-nxs2-qemu")
RUN = os.environ.get("DECK_RUN") or os.path.join(ROOT, "work", "run")        # another folder and port: a second deck
IMAGES = os.path.join(ROOT, "work", "images")        # every picture the tools make; may be emptied at any time
QMP, GDB = os.path.join(RUN, "qmp.sock"), os.path.join(RUN, "gdb.sock")
SOCKETS = "-qmp unix:{0}/qmp.sock,server,nowait -gdb unix:{0}/gdb.sock,server,nowait"
KEYPORT = int(os.environ.get("DECK_PORT", 40177))


class Qmp:
    def __init__(self):
        self.s = socket.socket(socket.AF_UNIX)
        self.s.settimeout(30)
        self.s.connect(QMP)
        self.f = self.s.makefile("rw")
        self.f.readline()
        self("qmp_capabilities")

    def __call__(self, cmd, **args):
        self.f.write(json.dumps({"execute": cmd, "arguments": args}) + "\n")
        self.f.flush()
        while True:
            r = json.loads(self.f.readline())
            if "error" in r:
                raise RuntimeError(f"{cmd}: {r['error']['desc']}")
            if "return" in r:
                return r["return"]

    def hmp(self, line):
        return self("human-monitor-command", **{"command-line": line})

    def close(self):
        """the emulator listens to one of these at a time"""
        self.f.close()
        self.s.close()


class Gdb:
    """Just enough of the gdb remote protocol to write memory."""

    def __init__(self):
        self.s = socket.socket(socket.AF_UNIX)
        self.s.settimeout(10)
        self.s.connect(GDB)

    def cmd(self, body):
        self.s.sendall(b"$%s#%02x" % (body, sum(body) & 255))
        buf = b""
        while not re.search(rb"\$[^#]*#..", buf):
            buf += self.s.recv(65536)
        self.s.sendall(b"+")
        return re.search(rb"\$([^#]*)#..", buf).group(1)

    def write(self, addr, data):
        for i in range(0, len(data), 1024):
            chunk = data[i:i + 1024]
            r = self.cmd(b"M%x,%x:%s" % (addr + i, len(chunk), chunk.hex().encode()))
            if r != b"OK":
                raise RuntimeError(f"write at {addr + i:#x} refused: {r!r}")

    def packet(self):
        buf = b""
        while not re.search(rb"\$[^#]*#..", buf):
            buf += self.s.recv(65536)
        self.s.sendall(b"+")
        return re.search(rb"\$([^#]*)#..", buf).group(1)

    def regs(self):
        """r0..r15, pc, pr"""
        return struct.unpack("<18I", bytes.fromhex(self.cmd(b"g").decode())[:72])

    def read(self, addr, size):
        return bytes.fromhex(self.cmd(b"m%x,%x" % (addr, size)).decode())

    def cont(self, timeout=10):
        """run until the next stop; False if nothing stopped it in time"""
        self.s.sendall(b"$c#63")
        self.s.settimeout(timeout)
        try:
            self.packet()
            return True
        except socket.timeout:
            self.s.sendall(b"\x03")
            self.s.settimeout(10)
            self.packet()
            return False
        finally:
            self.s.settimeout(10)

    def close(self):
        self.cmd(b"D")          # detach: the machine runs on
        self.s.close()


def write(addr, data):
    g = Gdb()
    try:
        g.write(addr, data)
    finally:
        g.close()


def dump(addr, size, path=None):
    path = path or os.path.join(RUN, "dump.bin")
    Qmp()("memsave", val=addr, size=size, filename=path)
    with open(path, "rb") as f:
        return f.read()


def peek(addr, n=1):
    return struct.unpack(f"<{n}I", dump(addr, 4 * n))


def shot(path):
    from PIL import Image
    ppm = os.path.join(RUN, "shot.ppm")
    Qmp()("screendump", filename=ppm)
    im = Image.open(ppm)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    im.save(path)
    return im


def key(spec):
    b, m, ms = (spec.split(":") + ["300"])[:3]
    socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(f"{b}:{m}:{ms}".encode(), ("127.0.0.1", KEYPORT))


def touch(x, y, ms=250):
    q = Qmp()

    def ev(down):
        q("input-send-event", events=[
            {"type": "abs", "data": {"axis": "x", "value": round(x * 32767 / 799)}},
            {"type": "abs", "data": {"axis": "y", "value": round(y * 32767 / 479)}},
            {"type": "btn", "data": {"down": down, "button": "left"}}])
    ev(True)
    time.sleep(ms / 1000)
    ev(False)


def unplug():
    """pull the USB stick out"""
    q = Qmp()
    try:
        for x in q("qom-list", path="/machine/peripheral-anon"):
            if "usb-storage" in x["type"]:
                q("device_del", id="/machine/peripheral-anon/" + x["name"])
        if any(x["name"] == "stick" for x in q("qom-list", path="/machine/peripheral")):
            q("device_del", id="stick")
            time.sleep(.2)
            q.hmp("drive_del stickimage")
    finally:
        q.close()


def plug(image, keep=False):
    """put a stick in: an image file. keep: what the player writes stays in the file"""
    q = Qmp()
    try:
        r = q.hmp(f"drive_add 0 if=none,id=stickimage,file={os.path.abspath(image)},format=raw,snapshot={'off' if keep else 'on'}").strip()
        if r != "OK":
            raise RuntimeError(r)
        q("device_add", driver="usb-storage", id="stick", drive="stickimage", port="1")
    finally:
        q.close()


def start(point="loaded", extra_env=None, args=""):
    """args: more QEMU options, for one that does not change the machine (-plugin)"""
    os.makedirs(RUN, exist_ok=True)
    for p in (QMP, GDB):
        if os.path.exists(p):
            os.unlink(p)
    env = dict(os.environ, SNAPSHOT=point, GUI_DISPLAY="none", NOSOUND="1", CDJ_PANEL_KEYSOCK=str(KEYPORT),
               CDJ_PYTHON=os.path.join(EMU, ".venv", "bin", "python"),
               MAIN_ARGS=SOCKETS.format(RUN) + args, DECK_POINT_ARGS=SOCKETS.format(os.path.join(ROOT, "work", "run")),
               **(extra_env or {}))
    log = open(os.path.join(RUN, "start.log"), "w")
    p = subprocess.Popen([env["CDJ_PYTHON"], os.path.join(ROOT, "tools", "rig.py")], cwd=EMU, env=env, stdout=log, stderr=subprocess.STDOUT,
                         start_new_session=True)
    for _ in range(100):
        if os.path.exists(QMP):
            try:
                Qmp().hmp("info status")
                return p
            except OSError:
                pass
        if p.poll() is not None:
            break
        time.sleep(0.1)
    sys.exit("the emulator did not start; see work/run/start.log")


def stop():
    try:
        Qmp()("quit")
    except (OSError, ValueError):
        pass


if __name__ == "__main__":
    a = sys.argv[1:]
    n = lambda v: int(v, 0)
    if not a:
        sys.exit(__doc__)
    c, a = a[0], a[1:]
    if c == "start":
        start(*a)
    elif c == "stop":
        stop()
    elif c == "shot":
        print(a[0], shot(a[0]).size)
    elif c == "key":
        for k in a:
            key(k)
    elif c == "touch":
        touch(*map(n, a))
    elif c == "peek":
        ad, cnt = n(a[0]), n(a[1]) if len(a) > 1 else 1
        w = peek(ad, cnt)
        for i in range(0, cnt, 4):
            print(f"{ad + 4 * i:08X}: " + " ".join(f"{v:08X}" for v in w[i:i + 4]))
    elif c == "dump":
        print(len(dump(n(a[0]), n(a[1]), os.path.abspath(a[2]))), "bytes")
    elif c == "poke":
        write(n(a[0]), struct.pack("<I", n(a[1])))
    elif c == "load":
        write(n(a[0]), open(a[1], "rb").read())
    else:
        sys.exit(__doc__)
