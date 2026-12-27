"""The 3-band analysis file (.2EX): read by the firmware's own loader."""
import struct

from conftest import STICK

TABLE, HEAP_FREE = 0x0B2268A4, 0x0C3697D0       # the analysis caches; free bytes of the firmware's heap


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


def test_evicted_tracks_give_their_memory_back(start):
    """the firmware keeps four tracks; make every load a miss and watch its heap"""
    player = start()
    free = []
    for i in range(6):
        g = player.d.Gdb()
        for t in cache(player):
            g.write(t["at"], struct.pack("<2I", 0xDEAD0000 + i, 0xBEEF))
        g.close()
        player.next_track("0x12:0x01" if i % 2 else "0x12:0x02")
        free.append(player.u32(HEAP_FREE))
    assert len(cache(player)) == 4
    assert max(free[-2:]) > min(free[-4:-2]) - 60000, free        # a leaked track would cost about 80,000 each time
