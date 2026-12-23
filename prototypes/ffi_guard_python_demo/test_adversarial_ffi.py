# Copyright 2026 The RattleX Contributors
# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""
P1-02c Prototype: Zero-copy round-trip & subprocess-isolated adversarial FFI fuzz suite
exercising `runtime/ffi_guard/slice_guard.h` and `guarded_rle_demo.c` (unverified C RLE demo,
not verified `zlib`).
"""

from __future__ import annotations

import array
import ctypes
import os
import pathlib
import random
import subprocess
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import rattlex_bridge as rb  # noqa: E402


class TestPythonGuardedFFIBridge(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.bridge = rb.RattleXGuardedRleDemo()

    def test_status_codes_have_fixed_values(self) -> None:
        # The other tests compare results with the bridge's own names
        codes = (
            rb.RX_OK,
            rb.RX_ERR_NULL_PTR,
            rb.RX_ERR_MISALIGNED,
            rb.RX_ERR_LEN_OVERFLOW,
            rb.RX_ERR_ADDR_WRAP,
            rb.RX_ERR_OVERLAP,
            rb.RX_ERR_INVALID_META,
            rb.RX_ERR_OUTPUT_TOO_SMALL,
            rb.RX_ERR_CORRUPT_STREAM,
        )
        self.assertEqual(codes, (0, -1, -2, -3, -4, -5, -6, -7, -8))

    def test_zero_copy_roundtrip_0b_to_4mib(self) -> None:
        rng = random.Random(0x524154544C4558)
        payloads = [
            b"",
            b"A",
            b"A" * 130,
            b"A" * 131 + b"BC" + b"Z" * 500,
            bytes(range(256)),
            rng.randbytes(4096),
            (b"\x00" * 1024 + rng.randbytes(1024)) * 32,  # 64 KiB mixed
            b"\x42" * (4 * 1024 * 1024),                 # 4 MiB compressible
            rng.randbytes(4 * 1024 * 1024),              # 4 MiB high-entropy
        ]
        for idx, raw in enumerate(payloads):
            # Test both immutable `bytes` and mutable `bytearray` via zero-copy memoryview
            comp = self.bridge.compress(memoryview(raw))
            decomp = self.bridge.decompress(comp, len(raw))
            self.assertEqual(decomp, raw, f"round-trip mismatch on payload #{idx} (len={len(raw)})")

            mut_in = bytearray(raw)
            comp2 = self.bridge.compress(mut_in)
            self.assertEqual(comp2, comp)

    def test_asm004_buffer_pin_lock_held_during_call(self) -> None:
        buf = bytearray(b"rattlex-pinned-buffer")
        with rb.pin_writable_buffer(buf) as (addr, nbytes, _mv):
            self.assertNotEqual(addr, 0)
            self.assertEqual(nbytes, len(buf))
            # While pinned for FFI (ASM-004), resizing the bytearray MUST raise BufferError
            with self.assertRaises(BufferError):
                buf.append(0xFF)
        # Lock released cleanly after context exits
        buf.append(0xFF)
        self.assertEqual(len(buf), len(b"rattlex-pinned-buffer") + 1)

    def test_overlapping_memoryview_slices_rejected(self) -> None:
        shared = bytearray(256)
        shared[:64] = b"RattleX-overlap-check!"[:22] * 2 + b"01234567890123456789"
        mv = memoryview(shared)
        try:
            # Identical buffer overlap
            with self.assertRaises(rb.GuardedFFIError) as ctx1:
                self.bridge.compress_into(mv[:64], mv[:128])
            self.assertEqual(ctx1.exception.code, rb.RX_ERR_OVERLAP)

            # Partial right overlap: src=[0..64), dst=[32..192)
            with self.assertRaises(rb.GuardedFFIError) as ctx2:
                self.bridge.compress_into(mv[0:64], mv[32:192])
            self.assertEqual(ctx2.exception.code, rb.RX_ERR_OVERLAP)

            # Exact adjacent non-overlapping slices: src=[0..64), dst=[64..256) MUST succeed
            written = self.bridge.compress_into(mv[0:64], mv[64:256])
            self.assertGreater(written, 16)
        finally:
            mv.release()

    def test_corrupt_streams_rejected_without_crash(self) -> None:
        valid = self.bridge.compress(b"hello formal verification world!" * 10)
        mutated = bytearray(valid)
        mutated[-1] ^= 0xFF  # CRC mismatch
        bad_cases = [
            b"",
            b"BAD!",
            valid[:15],      # truncated header
            valid[:-1],      # truncated body
            bytes(mutated),  # bit flip
            b"RXZ1" + (1000).to_bytes(8, "little") + (0).to_bytes(4, "little") + b"\x7f",  # OOB literal packet
        ]
        for bad in bad_cases:
            with self.assertRaises(rb.GuardedFFIError) as ctx:
                self.bridge.decompress(bad, 4096)
            self.assertEqual(ctx.exception.code, rb.RX_ERR_CORRUPT_STREAM)

    def test_subprocess_isolated_adversarial_ffi_fuzz_zero_crashes(self) -> None:
        """
        Execute all raw-pointer adversarial attacks (NULL, misaligned, u64::MAX overflow,
        address wraparound, overlapping buffers, plus 500 randomized invalid attacks) inside
        an isolated child process to prove 0 SIGSEGV / 0 SIGBUS.
        """
        child_script = r"""
import array, ctypes, pathlib, random, sys
sys.path.insert(0, sys.argv[1])
import rattlex_bridge as rb

so_path = pathlib.Path(sys.argv[2])
bridge = rb.RattleXGuardedRleDemo(so_path)
lib = bridge.lib

u64_max = (1 << 64) - 1
scratch = bytearray(4096)
scratch_addr = ctypes.addressof((ctypes.c_char * len(scratch)).from_buffer(scratch))
out_len = ctypes.c_uint64(0)
out_addr = ctypes.addressof(out_len)

# Aligned u64 arrays for typed align=8 tests
a_src = array.array("Q", [0x1122334455667788] * 16)
a_dst = array.array("Q", [0] * 16)
src_u64 = a_src.buffer_info()[0]
dst_u64 = a_dst.buffer_info()[0]
assert src_u64 % 8 == 0 and dst_u64 % 8 == 0

# 1. Valid typed align=8 call succeeds
assert lib.rx_guarded_u64_xor_copy(src_u64, 16, dst_u64, 16, 0xFF) == rb.RX_OK
assert a_dst[0] == (0x1122334455667788 ^ 0xFF)

# 2. NULL pointer with non-zero length -> RX_ERR_NULL_PTR (-1)
assert lib.rx_guarded_compress(0, 64, scratch_addr, 256, out_addr) == rb.RX_ERR_NULL_PTR
assert lib.rx_guarded_compress(scratch_addr, 64, 0, 256, out_addr) == rb.RX_ERR_NULL_PTR
assert lib.rx_guarded_compress(scratch_addr, 64, scratch_addr + 512, 256, 0) == rb.RX_ERR_NULL_PTR
assert lib.rx_guarded_u64_xor_copy(0, 4, dst_u64, 4, 0) == rb.RX_ERR_NULL_PTR

# 3. Misaligned pointers for align=8 typed slice & out_len_ptr -> RX_ERR_MISALIGNED (-2)
for delta in (1, 2, 3, 4, 5, 6, 7):
    assert lib.rx_guarded_u64_xor_copy(src_u64 + delta, 4, dst_u64, 4, 0) == rb.RX_ERR_MISALIGNED
    assert lib.rx_guarded_u64_xor_copy(src_u64, 4, dst_u64 + delta, 4, 0) == rb.RX_ERR_MISALIGNED
assert lib.rx_guarded_compress(scratch_addr, 16, scratch_addr + 512, 256, scratch_addr + 1025) == rb.RX_ERR_MISALIGNED

# 4. Byte-length overflow (u64::MAX, u64::MAX // 8 + 1) -> RX_ERR_LEN_OVERFLOW (-3)
assert lib.rx_guarded_u64_xor_copy(src_u64, u64_max, dst_u64, 16, 0) == rb.RX_ERR_LEN_OVERFLOW
assert lib.rx_guarded_u64_xor_copy(src_u64, (u64_max // 8) + 1, dst_u64, 16, 0) == rb.RX_ERR_LEN_OVERFLOW
assert lib.rx_guarded_u64_xor_copy(src_u64, 4, dst_u64, (u64_max // 8) + 1, 0) == rb.RX_ERR_LEN_OVERFLOW

# 5. Address wraparound -> RX_ERR_ADDR_WRAP (-4)
assert lib.rx_guarded_compress(u64_max, 1, scratch_addr, 256, out_addr) == rb.RX_ERR_ADDR_WRAP
assert lib.rx_guarded_compress(scratch_addr, 16, u64_max - 10, 32, out_addr) == rb.RX_ERR_ADDR_WRAP
assert lib.rx_guarded_u64_xor_copy(u64_max - 7, 2, dst_u64, 4, 0) == rb.RX_ERR_ADDR_WRAP

# 6. Overlapping buffers (identical, partial, out_len overlapping dst) -> RX_ERR_OVERLAP (-5)
assert lib.rx_guarded_compress(scratch_addr, 64, scratch_addr, 128, out_addr) == rb.RX_ERR_OVERLAP
assert lib.rx_guarded_compress(scratch_addr, 64, scratch_addr + 63, 128, out_addr) == rb.RX_ERR_OVERLAP
assert lib.rx_guarded_compress(scratch_addr, 64, scratch_addr + 256, 256, (scratch_addr + 264) & ~7) == rb.RX_ERR_OVERLAP
assert lib.rx_guarded_u64_xor_copy(src_u64, 8, src_u64 + 8, 8, 0) == rb.RX_ERR_OVERLAP

# 7. 500 randomized adversarial FFI attack trials -> must NEVER segfault and must return < 0
rng = random.Random(20261222)
for _ in range(500):
    kind = rng.randrange(5)
    if kind == 0:  # NULL
        rc = lib.rx_guarded_u64_xor_copy(0, rng.randint(1, 64), dst_u64, 64, 0)
        assert rc == rb.RX_ERR_NULL_PTR
    elif kind == 1:  # Misaligned
        rc = lib.rx_guarded_u64_xor_copy(src_u64 + rng.randint(1, 7), rng.randint(1, 8), dst_u64, 8, 0)
        assert rc == rb.RX_ERR_MISALIGNED
    elif kind == 2:  # Length overflow
        big = rng.randint((u64_max // 8) + 1, u64_max)
        rc = lib.rx_guarded_u64_xor_copy(src_u64, big, dst_u64, 8, 0)
        assert rc == rb.RX_ERR_LEN_OVERFLOW
    elif kind == 3:  # Address wraparound
        ptr = (u64_max - rng.randint(0, 64)) & ~7
        rc = lib.rx_guarded_u64_xor_copy(ptr, 16, dst_u64, 16, 0)
        assert rc == rb.RX_ERR_ADDR_WRAP
    else:  # Overlap
        off = rng.randint(0, 7) * 8
        rc = lib.rx_guarded_u64_xor_copy(src_u64, 8, src_u64 + off, 8, 0)
        assert rc == rb.RX_ERR_OVERLAP

print("ADVERSARIAL_SUBPROCESS_PASS_500")
"""
        proc = subprocess.run(
            [
                sys.executable,
                "-c",
                child_script,
                str(pathlib.Path(__file__).resolve().parent),
                str(self.bridge.so_path),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(
            proc.returncode,
            0,
            f"adversarial subprocess crashed/failed (rc={proc.returncode}):\n"
            f"stdout={proc.stdout}\nstderr={proc.stderr}",
        )
        self.assertIn("ADVERSARIAL_SUBPROCESS_PASS_500", proc.stdout)


if __name__ == "__main__":
    unittest.main()
