"""The 3-band analysis file (.2EX): read by the firmware's own loader."""
import os
import struct
import time

import pytest
from conftest import MODEW, POSMS, STICK

OPEN, CLOSE = 0x093847AE, 0x093847DE            # the firmware's file functions
TABLE, HEAP_FREE = 0x0B2268A4, 0x0C3697D0       # the analysis caches; free bytes of the firmware's heap
SEMAPHORES = 0x0CFCC5C8                         # the system's, by number; 83 is the lock of the analysis loader


def cache(player):
    """the tracks kept in memory, latest last: [{extension: {tag: (address, size)}}]"""
    base = player.u32(TABLE)
    n, *at = struct.unpack("<5I", player.bytes(base + 0x420, 20))
    out = []
    for p in at[:n]:
        t = {"at": p}
        for k in range(4):
            x = 0xF40 if k == 0 else 0x11E8 + (k - 1) * 0x2A8
            name = "EXT" if k == 0 else player.bytes(p + 0x1144 + (k - 1) * 0x2A8, 8).decode("utf-16-le").split("\0")[0]
            m, *e = struct.unpack("<33I", player.bytes(p + x, 132))
            if name:
                t[name] = {struct.pack("<I", e[4 * i + 1]).decode("latin1"): (e[4 * i + 3], e[4 * i + 2])
                           for i in range(min(m, 8))}
        out.append(t)
    return out


def sections(d):
    out, i = {}, struct.unpack_from(">I", d, 4)[0]
    while i + 12 <= len(d):
        n = struct.unpack_from(">I", d, i + 8)[0]
        out[d[i:i + 4].decode("latin1")] = d[i:i + n]
        i += n
    return out


def test_three_band_data_is_loaded(start, stick):
    player = start()
    for _ in range(2):
        player.next_track()
        t = cache(player)[-1]
        assert set(t["2EX"]) >= {"PWV6", "PWV7"}
        files = [sections(f["2EX"]) for f in stick.values()]
        for tag in ("PWV6", "PWV7"):
            at, size = t["2EX"][tag]
            got = player.bytes(at, size)
            # the loader turns the section's header round; the entries are as in the file
            assert any(got[24:] == f[tag][24:] for f in files), tag


def test_stick_without_2ex_still_loads(start, stick):
    def rename(player):                         # in QEMU's temporary overlay: the image is not touched
        data = open(STICK, "rb").read(64 << 20)
        i, n = data.find(b"ANLZ00002EX"), 0
        while i >= 0:
            player.monitor(f'qemu-io usbstk "write -P 0x59 {i + 10} 1"')
            i, n = data.find(b"ANLZ00002EX", i + 1), n + 1
        assert n == len(stick)
    player = start(rename)
    player.next_track()
    t = cache(player)[-1]
    assert "PWV5" in t["EXT"] and "2EX" not in t
    assert player.alive()


def forget(player, i):
    """no track in memory is recognised any more: the next load reads its files"""
    g = player.d.Gdb()
    for t in cache(player):
        g.write(t["at"], struct.pack("<2I", 0xDEAD0000 + i, 0xBEEF))
    g.close()


@pytest.mark.parametrize("how", ["damaged", "gone"])
def test_only_the_2ex_can_be_read(start, stick, how):
    """damaged files, or a stick pulled out while a track loads. The loader's lock was not given back then, and the player
    loaded nothing any more, from no stick, until it was turned off"""
    def spoil(player):                          # in QEMU's temporary overlay
        data = open(STICK, "rb").read()
        for f in stick.values():
            for e in ("DAT", "EXT"):
                if how == "damaged":
                    player.monitor(f'qemu-io usbstk "write -P 0x59 {data.index(f[e])} 512"')
        for e in (b"DAT", b"EXT") if how == "gone" else ():
            i = data.find(b"ANLZ0000" + e)
            while i >= 0:
                player.monitor(f'qemu-io usbstk "write -P 0x59 {i + 10} 1"')
                i = data.find(b"ANLZ0000" + e, i + 1)
    player = start(spoil)
    for i in range(4):
        forget(player, i)
        player.next_track("0x12:0x01" if i % 2 else "0x12:0x02")
        player.wait(lambda: player.u32(POSMS) > 300, "it to play", 6)
    assert any("2EX" in c for c in cache(player))
    assert player.alive()


@pytest.mark.parametrize("length", [11, 0x7FFFFFFF, 0xFFFFFFF0], ids=["short", "huge", "negative"])
def test_a_wrong_length_does_not_stop_the_player(start, stick, length):
    """the length of one section wrong in each file. The original clears as much memory as it says there: with less than the
    section's header that is all of it, and the player stops dead, sound included (seen on the original too)"""
    def spoil(player):                          # in QEMU's temporary overlay
        data = open(STICK, "rb").read()
        for f in stick.values():
            for e, b in f.items():
                first = struct.unpack_from(">I", b, 4)[0]
                at = next(i for i in range(first, len(b)) if b[i:i + 4] in (b"PCOB", b"PQTZ", b"PWV3", b"PWV7"))
                for k, byte in enumerate(struct.pack(">I", length)):
                    player.monitor(f'qemu-io usbstk "write -P {byte} {data.index(b) + at + 8 + k} 1"')
    player = start(spoil)
    for i in range(4):
        forget(player, i)
        player.next_track("0x12:0x01" if i % 2 else "0x12:0x02")
        player.wait(lambda: player.u32(POSMS) > 300, "it to play", 6)
    assert player.alive()


def test_a_damaged_track_looked_at_in_a_list(start, stick, tmp_path):
    """neither the .DAT file (refused before it is read) nor the .EXT file (broken half-way) is any good: a list asks for the
    .DAT file of the track played before again. The original then forgot to give the loader's lock back (seen on it too): the
    next list waited for it for ever, and no track loaded any more"""
    data, img = bytearray(open(STICK, "rb").read()), str(tmp_path / "damaged.img")
    for f in stick.values():
        at = data.index(f["DAT"]) + struct.unpack_from(">I", f["DAT"], 4)[0]
        data[at + 8:at + 12] = b"\xFF" * 4                                       # the length of the first section
        at = data.index(f["EXT"]) + f["EXT"].index(b"PCO2")
        data[at + 4:at + 8] = struct.pack(">I", 12)                             # a header without its fields
    with open(img, "wb") as f:
        f.write(data)
    player = start()
    player.change_stick(img)
    for _ in range(2):
        player.next_track()
        time.sleep(2)
    for _ in range(2):                          # the first visit lost the lock, the second waited for it for ever
        player.key("0x13:0x04")
        player.wait(lambda: player.u32(MODEW) == 2, "the list", 4)
        time.sleep(5)                           # it asks after three
        assert struct.unpack("<H", player.bytes(player.u32(SEMAPHORES + 4 * 83) + 4, 2)) == (1,), "the loader's lock is free"
        player.key("0x11:0x01")
        player.wait(lambda: player.u32(MODEW) == 1 and player.title(), "the track", 6)
        player.next_track()
        time.sleep(2)


def test_every_analysis_file_is_closed_again(start):
    """a handle lost with each track, and the player hangs after some ten of them"""
    import cost
    player = start(args=cost.args())
    player.wait(lambda: os.path.exists(cost.out()), "the counter", 5)
    a = cost.read()
    for i in range(4):
        forget(player, i)
        player.next_track("0x12:0x01" if i % 2 else "0x12:0x02")
    time.sleep(2)
    d = {k: (v[0] - a.get(k, (0, 0))[0], 0) for k, v in cost.read().items()}
    # the original closes one file twice, once, a second after the first track: seen here or not, as the machine is slow or fast
    assert cost.runs(d, OPEN) >= 4 * 3 and cost.runs(d, CLOSE) - cost.runs(d, OPEN) in (0, 1)


def test_evicted_tracks_give_their_memory_back(start):
    """the firmware keeps four tracks; make every load a miss and watch its heap"""
    player = start()

    def settled():
        """free bytes, once the neighbour that is read ahead has arrived too"""
        seen = []
        player.wait(lambda: seen.append(player.u32(HEAP_FREE)) or len(seen) > 8 and len(set(seen[-8:])) == 1, "a quiet heap", 10)
        return seen[-1]
    free = []
    for i in range(8):                          # there and back: every other time the same tracks are in memory
        forget(player, i)
        player.next_track("0x12:0x01" if i % 2 else "0x12:0x02")
        free.append(settled())
    assert len(cache(player)) == 4
    # full from the third load on. It then swings by 90,000 with the neighbours that are in memory; a lost track costs
    # about 80,000 each time
    assert max(free[2:]) - min(free[2:]) < 200000, free
