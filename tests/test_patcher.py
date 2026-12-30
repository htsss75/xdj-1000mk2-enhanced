"""The page that makes our update file (patcher/) gives what tools/update.py gives, holds nothing of Pioneer's, and takes no other file.
Its script runs in Node.js here; the page around it was tried in a browser."""
import json
import os
import shutil
import struct
import subprocess

import fw
import image
import numpy as np
import patcher
import pytest
import update

RUN = """const fs = require("fs"), { patched } = require(process.argv[1]), read = f => new Uint8Array(fs.readFileSync(f));
patched(read(process.argv[2]), read(process.argv[3])).then(b => fs.writeFileSync(process.argv[4], b), e => { console.error(e.message); process.exit(1); });"""


@pytest.fixture(scope="module")
def whole(built):
    return image.image(built)


@pytest.fixture(scope="module")
def patch(whole):
    return patcher.patch(image.official(), whole)


def run(tmp_path, official, patch):
    files = [str(tmp_path / n) for n in ("official", "patch", "out")]
    for name, b in zip(files, (official, patch)):
        with open(name, "wb") as f:
            f.write(b)
    r = subprocess.run(["node", "-e", RUN, os.path.join(patcher.PAGE, "patcher.js"), *files], capture_output=True, text=True, timeout=120)
    if r.returncode:
        return r.stderr.strip()
    with open(files[2], "rb") as f:
        return f.read()


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node.js")
def test_the_same_file(whole, patch, tmp_path):
    official = image.official()
    assert run(tmp_path, official, patch) == update.ours(official, image.packed(whole))
    assert run(tmp_path, official[:-1] + b"\0", patch) == "not the official file"
    assert run(tmp_path, official[:9000000], patch) == "not the official file"
    changed = patch[:-1000] + bytes([patch[-1000] ^ 255]) + patch[-999:]
    assert run(tmp_path, official, changed) == "not the file that was tested"


def test_nothing_of_pioneers(whole, patch):
    """what is in it is what differs, and no more: no byte of the original comes along, and none of the logo"""
    size, = struct.unpack_from("<I", patch)
    head = json.loads(patch[4:4 + size])
    old = np.frombuffer(fw.D[:patcher.END], np.uint8)
    for at, n in head["pieces"]:
        if at < patcher.END:
            assert at + n <= patcher.END and (old[at:at + n] != np.frombuffer(whole[at:at + n], np.uint8)).all()
        for a, _ in head["logo"]["to"]:
            assert at + n <= a or at >= a + 2 * head["logo"]["dots"]
    inside = sum(n for at, n in head["pieces"] if at < patcher.END)
    assert 0 < inside < 3000 and patcher.page(patch).count("<script") == 2
