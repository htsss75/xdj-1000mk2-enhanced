"""the large covers' decoder, built for this computer: right pictures, and nothing worse than "no picture" for damaged files"""
import io
import subprocess

import numpy as np
import pytest
from conftest import ROOT
from PIL import Image, ImageDraw, ImageFilter

SIZE = 240


@pytest.fixture(scope="module")
def decoder(tmp_path_factory):
    out = tmp_path_factory.mktemp("jpeg") / "jpeg"
    subprocess.run(["cc", "-g", "-O1", "-Wall", "-Wextra", "-Werror", "-fsanitize=address,undefined", "-fno-sanitize-recover=all", "-o", out, f"{ROOT}/tests/jpeg.c"], check=True)
    return out


def drawing(size=(SIZE, SIZE)):
    im = Image.new("RGB", size, (30, 60, 160))
    d = ImageDraw.Draw(im)
    d.ellipse([size[0] * .3, size[1] * .2, size[0] * .9, size[1] * .8], fill=(240, 220, 40))
    d.polygon([(0, size[1]), (0, size[1] * .4), (size[0] * .5, size[1])], fill=(180, 20, 60))
    x = np.linspace(0, 60, size[0])[None, :, None]
    return Image.fromarray(np.clip(np.asarray(im) + x, 0, 255).astype("u1")).filter(ImageFilter.GaussianBlur(1.5))


def jpeg(im, **how):
    f = io.BytesIO()
    im.save(f, "JPEG", **{"quality": 88, "subsampling": 2, **how})
    return f.getvalue()


def decode(decoder, tmp_path, *files):
    names = []
    for i, d in enumerate(files):
        names.append(tmp_path / f"{i}.jpg")
        names[-1].write_bytes(d)
    out = []
    for line in subprocess.run([decoder, *names], check=True, capture_output=True, text=True).stdout.splitlines():
        if line == "no":
            out.append(None)
            continue
        w, h, dots = line.split()
        v = np.frombuffer(bytes.fromhex(dots), ">u2").reshape(int(h), int(w)).astype(int)
        out.append(np.stack([v >> 11 << 3 | v >> 13, (v >> 5 & 63) << 2 | v >> 9 & 3, (v & 31) << 3 | v >> 2 & 7], 2))
    return out


@pytest.mark.parametrize("how", [dict(subsampling=0), dict(subsampling=1), dict(subsampling=2), dict(quality=30), dict(quality=100), dict(optimize=True), dict(restart_marker_blocks=7)],
                         ids=lambda h: "-".join(f"{k}{v}" for k, v in h.items()))
def test_the_picture_is_right(decoder, tmp_path, how):
    ims = drawing(), drawing((80, 80)), drawing((237, 101)), drawing((1, 1)), drawing().convert("L")
    files = [jpeg(im, **how) for im in ims]
    for d, got in zip(files, decode(decoder, tmp_path, *files)):
        want = np.asarray(Image.open(io.BytesIO(d)).convert("RGB")).astype(int)        # as another decoder has it
        assert got is not None and got.shape == want.shape
        assert np.abs(got - want).mean() < 4


def test_other_kinds_are_refused(decoder, tmp_path):
    im = drawing()
    files = jpeg(im, progressive=True), jpeg(drawing((SIZE + 1, 100))), jpeg(im.convert("CMYK")), b"", b"\xff\xd8", b"\x89PNG" + bytes(100)
    assert decode(decoder, tmp_path, *files) == [None] * len(files)


def test_half_a_file_is_no_picture(decoder, tmp_path):
    whole = jpeg(drawing())
    files = [whole[:len(whole) * i // 40] for i in range(40)]
    assert decode(decoder, tmp_path, *files) == [None] * len(files)
    assert decode(decoder, tmp_path, whole[:-2])[0] is not None     # only the mark at its end is missing


def test_damaged_files_do_no_harm(decoder, tmp_path):
    """the compiler's checks for memory and numbers are on: the first step beyond ends the program"""
    names = []
    for i, how in enumerate((dict(), dict(subsampling=0), dict(restart_marker_blocks=7), dict(quality=100))):
        names.append(tmp_path / f"{i}.jpg")
        names[-1].write_bytes(jpeg(drawing(), **how))
    jobs = [subprocess.Popen([decoder, "damage", "3000", n], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for n in names]
    for j in jobs:
        out, err = j.communicate()
        assert j.returncode == 0, err[-2000:]
        assert 0 < int(out.split()[0]) < 3000           # some still made a picture, or the damage would be at the wrong places
