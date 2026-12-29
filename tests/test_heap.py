"""Memory given back while the firmware holds all tasks still (deck/heap.c). Its heap's lock is refused then, and the original changes the
heap all the same, whoever is in the middle of it. Ours puts that memory aside, and gives it back with the next that has the lock."""
import struct

from conftest import MODEW
from heap import ASIDE, HEAP, USED, walk
from test_screen import NAV

STAND, GO = 0x09587D40, 0x09587DD4              # nobody else may run from now on; they may again
HOOK, STOCK = 0x09382C34, 0x0942FD6E            # where the firmware has the function that gives back, and its own


def late(player):
    """what is aside, how often something was put there, how often it was given back"""
    return player.d.peek(player.u32(0x0A000000 + 4 * 23), 3)


class Call:
    """stops where memory is given back, and can have that done under other circumstances"""
    def __init__(self, player, at):
        self.g, self.at = player.d.Gdb(), at
        r = self.to(at)
        self.heap, self.memory, self.stack, self.back = r[4], r[5], r[15], r[17]

    def to(self, at, stack=None):
        """runs until our task is there; the others may come by"""
        self.g.cmd(b"Z0,%x,2" % at)
        while True:
            assert self.g.cont(20), f"nobody comes to {at:#x}"
            r = self.g.regs()
            if r[16] == at and stack in (None, r[15]):
                self.g.cmd(b"z0,%x,2" % at)
                return r
            self.g.cmd(b"z0,%x,2" % at)
            self.g.s.sendall(b"$s#73")
            self.g.packet()
            self.g.cmd(b"Z0,%x,2" % at)

    def call(self, what, back, *a):
        for n, v in *enumerate(a, 4), (17, back), (16, what):
            assert self.g.cmd(b"P%x=" % n + struct.pack("<I", v).hex().encode()) == b"OK"
        self.to(back, self.stack)

    def give(self):
        """the memory, while no other task may run"""
        self.call(STAND, self.back)
        self.call(self.at, self.back, self.heap, self.memory)

    def end(self):
        size = struct.unpack("<I", self.g.read(self.memory - 4, 4))[0]
        return struct.unpack("<I", self.g.read(self.memory - 8 + size, 4))[0]


def test_given_back_while_all_stand_still(player):
    """it is put aside: the heap is not touched. Given back twice, it counts once. The next one gives it back, and all adds up"""
    ours = player.u32(HOOK)
    assert ours == player.u32(0x0A000000 + 4 * 22) != STOCK
    before = late(player)
    assert not before[0] and before[1] == before[2]
    player.key("0x13:0x04")                     # the list, and back: that uses the heap
    c = Call(player, ours)
    try:
        assert c.heap == HEAP and c.end() == USED
        was = c.g.read(HEAP, 32)
        c.give()
        assert struct.unpack("<3I", c.g.read(player.u32(0x0A000000 + 4 * 23), 12)) == (c.memory, before[1] + 1, before[2])
        assert c.end() == ASIDE and c.g.read(HEAP, 32) == was
        c.give()
        assert struct.unpack("<3I", c.g.read(player.u32(0x0A000000 + 4 * 23), 12)) == (c.memory, before[1] + 1, before[2])
        assert c.g.read(HEAP, 28) == was[:28] and struct.unpack("<I", c.g.read(HEAP + 28, 4))[0] == struct.unpack("<I", was[28:])[0] + 1
        c.call(GO, c.back)
    finally:
        c.g.close()
    player.wait(lambda: player.u32(MODEW) == 2, "the list")
    player.touch(*NAV["browse"][1])
    player.wait(lambda: player.u32(MODEW) == 1, "the playing screen")
    player.wait(lambda: late(player) == (0, before[1] + 1, before[2] + 1), "it to be given back")
    assert walk().get("aside") == 0 and player.alive()


def test_the_original_does_it_all_the_same(start):
    """why this is there: the same call changes the original's heap, lock or not"""
    player = start(ours=False)
    player.key("0x13:0x04")
    c = Call(player, STOCK)
    try:
        was = c.g.read(HEAP, 32)
        c.give()
        assert c.g.read(HEAP, 32) != was
        c.call(GO, c.back)
    finally:
        c.g.close()


def test_the_heap_stays_whole(player):
    """tracks go and come"""
    for _ in range(4):
        player.next_track()
    now = walk()
    assert "damaged" not in now and (now["aside"] > 0) == (late(player)[0] > 0)
