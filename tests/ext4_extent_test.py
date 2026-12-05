"""Regression cases for logical ext4 blocks and unwritten extents."""
from pathlib import Path
import struct
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "host"))
from ext4 import Ext4, Inode, S_IFREG

BLOCK_SIZE = 1024


def extent(logical, length, physical):
    return struct.pack("<IHHI", logical, length, physical >> 32, physical & 0xFFFFFFFF)


def index(logical, child):
    return struct.pack("<IIHH", logical, child & 0xFFFFFFFF, child >> 32, 0)


def node(depth, *entries):
    return struct.pack("<HHHHI", 0xF30A, len(entries), 4, depth, 0) + b"".join(entries)


def inode(size, root):
    return Inode(number=1, mode=S_IFREG, uid=0, size=size, atime=0, ctime=0,
                 mtime=0, dtime=0, gid=0, links_count=1, blocks=0, flags=0x80000,
                 i_block=root.ljust(60, b"\0"))


class Ext4ExtentTests(unittest.TestCase):
    def setUp(self):
        self.reader = Ext4.__new__(Ext4)
        self.reader.sb = SimpleNamespace(block_size=BLOCK_SIZE, has_extents=True)
        self.blocks = {}
        self.reader.read_block = Mock(side_effect=self.blocks.__getitem__)

    def test_sparse_offsets_across_leaves_and_partial_tail(self):
        first, second = b"A" * BLOCK_SIZE, b"B" * BLOCK_SIZE
        self.blocks.update({100: node(0, extent(1, 1, 40)),
                            101: node(0, extent(3, 1, 50)), 40: first, 50: second})
        sample = inode(4 * BLOCK_SIZE + 7, node(1, index(1, 100), index(3, 101)))

        self.assertEqual(self.reader.file_blocks(sample), [0, 40, 0, 50, 0])
        self.assertEqual(self.reader.read_file(sample),
                         b"\0" * BLOCK_SIZE + first + b"\0" * BLOCK_SIZE + second + b"\0" * 7)

    def test_unwritten_extent_does_not_read_allocated_block(self):
        visible = b"A" * BLOCK_SIZE
        self.blocks.update({40: visible, 50: b"U" * BLOCK_SIZE, 51: b"U" * BLOCK_SIZE})
        sample = inode(3 * BLOCK_SIZE, node(0, extent(0, 1, 40), extent(1, 0x8002, 50)))

        self.assertEqual(self.reader.read_file(sample), visible + b"\0" * (2 * BLOCK_SIZE))
        self.reader.read_block.assert_called_once_with(40)

    def test_all_hole_file_preserves_length(self):
        sample = inode(BLOCK_SIZE + 7, node(0))

        self.assertEqual(self.reader.read_file(sample), b"\0" * sample.size)
        self.reader.read_block.assert_not_called()

    def test_0x8000_is_initialized_and_mapping_stops_at_eof(self):
        sample = inode(0x8000 * BLOCK_SIZE, node(0, extent(0, 0x8000, 42), extent(0x8000, 2, 50000)))

        self.assertEqual(self.reader.file_blocks(sample), list(range(42, 42 + 0x8000)))


if __name__ == "__main__":
    unittest.main()
