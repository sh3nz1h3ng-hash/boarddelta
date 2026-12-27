import random
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

import boarddelta as bd


class CodecTests(unittest.TestCase):
    def test_round_trip_across_boundaries(self):
        rng = random.Random(42)
        for n in (1, 2, 384, 401, 16383, 16384, 16385, 32768, 32769, 80000):
            base = rng.randbytes(n)
            for new in (base, b"header" + base, base[:n // 2] + b"x", rng.randbytes(n)):
                with self.subTest(n=n, target=len(new)):
                    self.assertEqual(bd.unpack(base, bd.pack(base, new)), new)

    def test_realignment_for_all_bit_offsets(self):
        base = random.Random(0).randbytes(15000)
        for shift in range(1, 8):
            with self.subTest(shift=shift):
                new = bytes((last << (8 - shift) & 255) | (now >> shift)
                            for last, now in zip(b"\0" + base, base))
                patch = bd.pack(base, new)
                self.assertLess(len(patch), len(new) // 10)
                self.assertEqual(bd.unpack(base, patch), new)

    def test_local_edit(self):
        base = random.Random(1).randbytes(100_000)
        new = base[:9000] + b"new text" + base[9012:]
        patch = bd.pack(base, new)
        self.assertLess(len(patch), len(new) // 3)
        self.assertEqual(bd.unpack(base, patch), new)

    def test_wrong_base_even_when_block_is_literal(self):
        patch = bd.pack(b"first", b"x")
        with self.assertRaisesRegex(ValueError, "base digest"):
            bd.unpack(b"other", patch)

    def test_frame_limits(self):
        for bad in (b"", bytes(bd.MAX_FRAME + 1)):
            with self.assertRaises(ValueError):
                bd.pack(bad, b"a")
            with self.assertRaises(ValueError):
                bd.pack(b"a", bad)
            with self.assertRaises(ValueError):
                bd.unpack(bad, b"patch")

    def test_incomplete_and_damaged_patches(self):
        base = b"first" * 6000
        patch = bd.pack(base, b"second" * 6000)
        for i in (0, 1, 71, 72, 73, 74, 75, len(patch) - 1):
            with self.subTest(cut=i), self.assertRaises(ValueError):
                bd.unpack(base, patch[:i])
        for i in (0, 5, 36, 68, 72, 73, 75):
            damaged = bytearray(patch)
            damaged[i] ^= 255
            with self.subTest(position=i), self.assertRaises(ValueError):
                bd.unpack(base, bytes(damaged))
        with self.assertRaises(ValueError):
            bd.unpack(base, patch + b"junk")

    def test_bad_length_and_excess_output(self):
        base = b"ref"
        patch = bd.pack(base, b"x")
        for size in (0, 2, bd.MAX_FRAME + 1):
            with self.assertRaises(ValueError):
                bd.unpack(base, patch[:68] + size.to_bytes(4, "big") + patch[72:])
        for data in (b"", zlib.compress(b"x" * 50000, wbits=-15), patch[75:] + b"more"):
            block = b"\0" + len(data).to_bytes(2, "big") + data
            with self.assertRaises(ValueError):
                bd.unpack(base, patch[:72] + block)


class FileTests(unittest.TestCase):
    def invoke(self, *args):
        return subprocess.run([sys.executable, "-m", "boarddelta", *args],
                              cwd=Path(__file__).resolve().parent,
                              capture_output=True, timeout=20)

    def test_round_trip_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            base, new, patch, output = [Path(directory) / name for name in
                                        ("old", "new", "update.bdl", "restored")]
            base.write_bytes(b"old")
            new.write_bytes(b"new")
            self.assertEqual(self.invoke("pack", base, new, patch).returncode, 0)
            self.assertEqual(self.invoke("unpack", base, patch, output).returncode, 0)
            self.assertEqual(output.read_bytes(), new.read_bytes())
            output.write_bytes(b"keep")
            for args in (("pack", base, new), ("unpack", base, patch)):
                self.assertNotEqual(self.invoke(*args, output).returncode, 0)
                self.assertEqual(output.read_bytes(), b"keep")

    def test_bad_patch_creates_no_output(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "input"
            output = Path(directory) / "out"
            source.write_bytes(b"invalid")
            self.assertNotEqual(self.invoke("unpack", source, source, output).returncode, 0)
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
