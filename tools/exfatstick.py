#!/usr/bin/env python3
"""The test stick as exFAT, in an image file; and back. macOS only (hdiutil).

  exfatstick.py make OUT.img [mbr|gpt|none] [scattered]
                                               the files of the emulator's FAT stick on a new exFAT one. scattered: on one
                                               that was full before, so in many pieces
  exfatstick.py read IMAGE FOLDER              check the image (fsck, changes nothing) and copy its files out

Works on image files only: no disk of this computer is ever named or written.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STICK = os.path.join(ROOT, "work", "cdj-nxs2-qemu", "extract", "usbmedia3.img")
LAYOUT = {"mbr": "MBRSPUD", "gpt": "GPTSPUD", "none": "NONE"}         # none: no partition table


def hdiutil(*args):
    return subprocess.run(["hdiutil", *args], check=True, capture_output=True, text=True).stdout


def files(folder, stick=STICK):
    """a FAT stick's files, into a folder"""
    from pyfatfs.PyFatFS import PyFatFS
    fs = PyFatFS(stick, offset=63 * 512, read_only=True)
    for p in fs.walk.files("/"):
        to = os.path.join(folder, p.lstrip("/"))
        os.makedirs(os.path.dirname(to), exist_ok=True)
        with open(to, "wb") as f:
            f.write(fs.readbytes(p))


def make(out, table="mbr", scattered=False, size="64m", stick=STICK, folder=None, cluster=None, piece=40000):
    """folder: its files, not a stick's. cluster: bytes in one. piece: how much of a file stays together at least when they are scattered"""
    with tempfile.TemporaryDirectory() as t:
        image, at = (os.path.join(t, n) for n in ("a.dmg", "at"))
        if not folder:
            folder = os.path.join(t, "files")
            files(folder, stick)
        os.makedirs(at)
        hdiutil("create", "-size", size, "-fs", "ExFAT", *(("-fsargs", f"-b {cluster}") if cluster else ()), "-volname", "EXFAT TEST",
                "-layout", LAYOUT[table], image)
        hdiutil("attach", image, "-nobrowse", "-noautoopen", "-mountpoint", at)
        try:
            if scattered:                                   # fill it with small files, then take out every second one
                for i in range(3000 if piece < 40000 else 100000):
                    try:
                        with open(os.path.join(at, f"fill{i}"), "wb") as f:
                            f.write(bytes(piece))
                    except OSError:
                        break
                for n in os.listdir(at):
                    if n.startswith("fill") and int(n[4:]) % 2:
                        os.unlink(os.path.join(at, n))
            subprocess.run(["cp", "-RX", folder + "/", at], check=True)
            for n in os.listdir(at):
                if n.startswith("fill") and int(n[4:]) % 8:         # and leave some of them
                    os.unlink(os.path.join(at, n))
        finally:
            hdiutil("detach", "-force", at)
        hdiutil("convert", image, "-format", "UDTO", "-o", os.path.join(t, "b"))        # plain sectors
        shutil.move(os.path.join(t, "b.cdr"), out)


def read(image, folder):
    """what fsck_exfat says; the files are in the folder then"""
    lines = hdiutil("attach", "-readonly", "-nomount", "-imagekey", "diskimage-class=CRawDiskImage", image).splitlines()
    disk = re.match(r"/dev/disk\d+", lines[0]).group()
    try:
        part = next((ln.split()[0] for ln in lines if re.search(r"Windows_NTFS|Microsoft Basic Data|ExFAT", ln)), disk)
        check = subprocess.run(["fsck_exfat", "-n", part.replace("/dev/", "/dev/r")], capture_output=True, text=True)
        with tempfile.TemporaryDirectory() as at:
            subprocess.run(["diskutil", "mount", "readOnly", "nobrowse", "-mountPoint", at, part], check=True, capture_output=True)
            try:
                shutil.copytree(at, folder, dirs_exist_ok=True, ignore=shutil.ignore_patterns(".*"))
            finally:
                subprocess.run(["diskutil", "unmount", "force", part], capture_output=True)
        return check.returncode, check.stdout + check.stderr
    finally:
        hdiutil("detach", "-force", disk)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["make"] and len(a) > 1:
        make(a[1], *a[2:3], scattered="scattered" in a)
    elif a[:1] == ["read"] and len(a) == 3:
        print(read(*a[1:])[1])
    else:
        sys.exit(__doc__)
