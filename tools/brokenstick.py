#!/usr/bin/env python3
"""The test stick with one file that is gone, or is something else, in an image file.

  brokenstick.py OUT.img

The file of its second track. rekordbox's database still has the track, so the lists show it, and it does not load.
"""
import shutil
import sys

from exfatstick import STICK

FILE = "/Contents/Test Artist One/Lab Tests/Midnight Drive.mp3"


def make(out, body=None):
    """body: what the file holds instead. None: there is no file"""
    from pyfatfs.PyFatFS import PyFatFS
    shutil.copyfile(STICK, out)
    fs = PyFatFS(out, offset=63 * 512)
    fs.remove(FILE)
    if body is not None:
        fs.writebytes(FILE, body)
    fs.close()


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1].startswith("-"):
        sys.exit(__doc__)
    make(sys.argv[1])
