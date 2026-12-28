#!/usr/bin/env python3
"""Two emulated players linked over Pro DJ Link.

  pair.py FOLDER [N ...]     start them, our screen on the players N (1, 2; default both), and stay until Ctrl-C.
                             FOLDER gets their sockets; a picture of both goes to work/images/pair.png

They start from a saved point: just booted, linked, no track loaded. It is made the first time (a minute
or so) and kept in work/run/pair. Each answers in half the speed of one alone, or less.
"""
import fcntl
import importlib.util
import os
import shutil
import socket
import subprocess
import sys
import time

import deck

POINT = os.path.join(deck.ROOT, "work", "run", "pair")
PLAYERNO, MODEW, TITLE = 0x0E3413C0, 0x13BCB740, 0x0DA77E0E


def ports(n):
    """n free ones in a row, for the keys"""
    while True:
        first, held = 0, []
        try:
            for i in range(n):
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                held.append(s)
                s.bind(("127.0.0.1", first + i if first else 0))
                first = first or s.getsockname()[1]
            return first
        except (OSError, OverflowError):
            pass
        finally:
            for s in held:
                s.close()


class Pair:
    """players: two modules like deck.py, each for one of them, in the order of their player numbers"""

    def __init__(self, folder, args=lambda run: ""):
        """args: more QEMU options for the player that has this folder, like cost.args"""
        self.args = args
        os.makedirs(POINT, exist_ok=True)
        with open(os.path.join(POINT, "lock"), "w") as lock:        # one makes it, the others wait
            fcntl.flock(lock, fcntl.LOCK_EX)
            if self.stamp() != self.saved():
                self.boot(folder, False)
                try:
                    self.save()
                finally:
                    self.stop()
        self.boot(folder, True)

    @staticmethod
    def stamp():
        """the point fits this emulator, this firmware and this stick only"""
        out = []
        for p in ("work/qemu-build/qemu-system-sh4", "work/cdj-nxs2-qemu/extract/xdj1000mk2/main_unpacked.bin", "work/cdj-nxs2-qemu/extract/usbmedia3.img"):
            s = os.stat(os.path.join(deck.ROOT, p))
            out.append(f"{p} {s.st_size} {s.st_mtime_ns}")
        return "\n".join(out)

    @staticmethod
    def saved():
        try:
            with open(os.path.join(POINT, "stamp")) as f:
                return f.read()
        except OSError:
            return None

    def boot(self, folder, restore):
        port, group = ports(2), f"239.77.77.9:{ports(1)}"
        env = dict(os.environ, DJLINK="1", GROUP=group, GUI_DISPLAY="none", NOSOUND="1", CDJ_PANEL_KEYSOCK=str(port), CDJ_MODEL="xdj1000mk2",
                   QEMU_BUILD=os.path.join(deck.ROOT, "work", "qemu-build"), QEMU_EB_BUILD=os.path.join(deck.ROOT, "work", "qemu-build-eb"))
        self.players, self.processes = [], []
        python = os.path.join(deck.EMU, ".venv", "bin", "python")
        for n in (1, 2):
            run = os.path.join(folder, str(n))
            shutil.rmtree(run, ignore_errors=True)
            os.makedirs(run)
            spec = importlib.util.spec_from_file_location(f"deck{n}", os.path.join(deck.ROOT, "tools", "deck.py"))
            d = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(d)
            d.RUN, d.QMP, d.GDB, d.KEYPORT = run, os.path.join(run, "qmp.sock"), os.path.join(run, "gdb.sock"), port + n - 1
            args = deck.SOCKETS.format(run) + (f" -incoming file:{POINT}/{n}.vm" if restore else "") + self.args(run)
            # the launcher's own command for this player, in a process that becomes the emulator
            code = ("import os; from launcher import deck, model; from launcher.layout import Layout; l = Layout(); "
                    f"a, e = deck.command(l, model.load('xdj1000mk2'), dict(os.environ), {n}); os.execvpe(a[0], a, e)")
            with open(os.path.join(run, "start.log"), "w") as log:
                self.processes.append(subprocess.Popen([python, "-c", code], cwd=deck.EMU, env=dict(env, MAIN_ARGS=args), stdout=log,
                                                       stderr=subprocess.STDOUT, start_new_session=True))
            self.players.append(d)
            if n == 1:                                              # a player says nothing on the network until it has an address
                self.processes.append(subprocess.Popen([python, os.path.join(deck.EMU, "scripts", "net", "dhcp_server.py"), group],
                                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True))
        try:
            self.wait(lambda: all(self.status(d) != "inmigrate" for d in self.players), 30)
            if restore:
                for d in self.players:
                    q = d.Qmp()
                    q("cont")
                    q.close()
            self.wait(lambda: sorted(d.peek(PLAYERNO)[0] for d in self.players) == [1, 2], 180)
        except BaseException:
            self.stop()
            raise
        self.players.sort(key=lambda d: d.peek(PLAYERNO)[0])

    @staticmethod
    def status(d):
        q = d.Qmp()
        try:
            return q("query-status")["status"]
        finally:
            q.close()

    def wait(self, what, seconds):
        t = time.time()
        while time.time() - t < seconds:
            for p in self.processes:
                if p.poll() is not None:
                    raise RuntimeError("an emulator stopped: see start.log")
            try:
                if what():
                    return
            except (OSError, ValueError):
                pass
            time.sleep(.2)
        raise RuntimeError("the two players did not get ready")

    def save(self):
        self.wait(lambda: all(d.peek(MODEW)[0] == 1 and d.dump(TITLE, 22).decode("utf-16-le") == "Not Loaded." for d in self.players), 60)
        time.sleep(15)                                              # they read their sticks and find each other
        qs = [(os.path.basename(d.RUN), d.Qmp()) for d in self.players]
        for _, q in qs:
            q("stop")
        for n, q in qs:
            q("migrate", uri=f"file:{POINT}/{n}.vm")
        for _, q in qs:
            while (s := q("query-migrate").get("status")) != "completed":
                if s in ("failed", "cancelled"):
                    raise RuntimeError("the point was not saved")
                time.sleep(.2)
            q.close()
        with open(os.path.join(POINT, "stamp"), "w") as f:
            f.write(self.stamp())

    def stop(self):
        for p in self.processes:
            p.terminate()
        for p in self.processes:
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()

    def shot(self, path):
        from PIL import Image
        out = Image.new("RGB", (1610, 480))
        for i, d in enumerate(self.players):
            out.paste(d.shot(os.path.join(d.RUN, "shot.png")), (810 * i, 0))
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        out.save(path)


if __name__ == "__main__":
    import tryui
    if len(sys.argv) < 2 or sys.argv[1].startswith("-"):
        sys.exit(__doc__)
    pair = Pair(os.path.abspath(sys.argv[1]))
    try:
        for n in [int(v) for v in sys.argv[2:]] or [1, 2]:
            tryui.install(d=pair.players[n - 1])
        time.sleep(3)
        pair.shot(os.path.join(deck.IMAGES, "pair.png"))
        for d in pair.players:
            print(f"player {d.peek(PLAYERNO)[0]}: keys to port {d.KEYPORT}, sockets in {d.RUN}")
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        pair.stop()
