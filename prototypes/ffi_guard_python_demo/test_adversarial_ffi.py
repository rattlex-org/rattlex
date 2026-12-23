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
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zlib
from typing import List, Tuple
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import rattlex_bridge as rb  # noqa: E402


# Calls the demo with buffers of exactly the size that it is told, so that gcc's sanitizers see any access
# beyond them. `rx_guarded_compress` is number 0, and `rx_guarded_decompress` number 1.
DRIVER = r"""
#include <stdio.h>
#include <stdlib.h>
#include "guarded_rle_demo.c"

int main(void) {
    uint64_t call[3]; /* Which one, the size of the input, and the room for the output */
    while (fread(call, 8, 3, stdin) == 3) {
        uint8_t *src = malloc(call[1]), *dst = malloc(call[2]);
        if (src == NULL || dst == NULL || fread(src, 1, call[1], stdin) != call[1]) return 3;
        uint64_t out[2] = {0, 12345};
        int32_t (*run)(uint64_t, uint64_t, uint64_t, uint64_t, uint64_t) =
            call[0] == 0 ? rx_guarded_compress : rx_guarded_decompress;
        out[0] = (uint64_t)run((uintptr_t)src, call[1], (uintptr_t)dst, call[2], (uintptr_t)&out[1]);
        if (fwrite(out, 8, 2, stdout) != 2) return 3;
        if (out[0] == 0 && fwrite(dst, 1, out[1], stdout) != out[1]) return 3;
        free(src);
        free(dst);
    }
    return 0;
}
"""


def frame(packets: bytes, size: int, crc: int) -> bytes:
    return b"RXZ1" + struct.pack("<QI", size, crc) + packets


def unpack_plainly(packets: bytes) -> Tuple[bytes, bool]:
    """What packets stand for, up to the first that isn't whole, and whether all are."""
    out = b""
    while packets:
        tag, size = packets[0], packets[0] + 1 if packets[0] < 128 else 1
        piece, packets = packets[1 : 1 + size], packets[1 + size :]
        if len(piece) != size:
            return out, False
        out += piece if tag < 128 else piece * (tag - 125)
    return out, True


def decompress_plainly(data: bytes, room: int) -> Tuple[int, bytes]:
    if len(data) < 16 or data[:4] != b"RXZ1":
        return rb.RX_ERR_CORRUPT_STREAM, b""
    size, crc = struct.unpack("<QI", data[4:16])
    if size > room:
        return rb.RX_ERR_OUTPUT_TOO_SMALL, b""
    out, whole = unpack_plainly(data[16:])
    if not whole or len(out) != size or zlib.crc32(out) != crc:
        return rb.RX_ERR_CORRUPT_STREAM, b""
    return rb.RX_OK, out


def random_bytes(rng: random.Random, pieces: int) -> bytes:
    """Runs and plain bytes, with lengths at the limits of a packet."""
    lengths = [0, 1, 2, 3, 4, 127, 128, 129, 130, 131, 132, 256, 260]
    out = b""
    for _ in range(rng.randrange(pieces)):
        length = rng.choice(lengths)
        out += rng.randbytes(1) * length if rng.random() < 0.5 else rng.randbytes(length)
    return out


class TestGuardedRleDemo(unittest.TestCase):
    """Compares the C demo with the plain Python above."""

    @classmethod
    def setUpClass(cls) -> None:
        directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        source, cls.program = pathlib.Path(directory.name) / "driver.c", pathlib.Path(directory.name) / "driver"
        source.write_text(DRIVER, encoding="utf-8")
        flags = ["-O1", "-g", "-Wall", "-Wextra", "-Werror", "-fsanitize=address,undefined"]
        guard = pathlib.Path(__file__).resolve().parents[2] / "runtime" / "ffi_guard"
        flags += ["-fno-sanitize-recover=all", f"-I{guard}"]
        subprocess.run(["gcc", *flags, str(source), "-o", str(cls.program)], check=True)

    def call(self, number: int, calls: List[Tuple[bytes, int]]) -> List[Tuple[int, bytes]]:
        given = b"".join(struct.pack("<3Q", number, len(src), room) + src for src, room in calls)
        done = subprocess.run([str(self.program)], input=given, capture_output=True, check=False)
        self.assertEqual((done.returncode, done.stderr.decode()[:3000]), (0, ""))
        results, at = [], 0
        for _ in calls:
            status, size = struct.unpack_from("<qQ", done.stdout, at)
            at += 16
            if status != rb.RX_OK:
                self.assertEqual(size, 12345, "an error leaves the output's length as it was")
                size = 0
            results.append((status, done.stdout[at : at + size]))
            at += size
        self.assertEqual(at, len(done.stdout))
        return results

    def test_compress_needs_no_more_room_than_it_says(self) -> None:
        rng = random.Random(0x5258)
        lib = rb.RattleXGuardedRleDemo().lib
        inputs = [rng.randbytes(size) for size in range(300)] + [random_bytes(rng, 6) for _ in range(700)]
        for src in inputs:
            bound = 16 + len(src) + (len(src) + 127) // 128
            self.assertEqual(lib.rx_guarded_compress_bound(len(src)), bound)
        for size, bound in ((2**64 - 1, 2**64 - 1), (2**63, 2**63 + 2**56 + 16)):
            self.assertEqual(lib.rx_guarded_compress_bound(size), bound)
        frames = []
        for src, (status, data) in zip(inputs, self.call(0, [(src, len(src) * 2 + 99) for src in inputs])):
            self.assertEqual((status, decompress_plainly(data, len(src))), (rb.RX_OK, (rb.RX_OK, src)))
            self.assertLessEqual(len(data), 16 + len(src) + (len(src) + 127) // 128)
            frames.append(data)
        for less in (0, 1, 2, 3, 17):
            rooms = [max(0, len(data) - less) for data in frames]
            for data, room, result in zip(frames, rooms, self.call(0, list(zip(inputs, rooms)))):
                expected = (rb.RX_OK, data) if room == len(data) else (rb.RX_ERR_OUTPUT_TOO_SMALL, b"")
                self.assertEqual(result, expected)

    def test_decompress_agrees_with_a_second_reader(self) -> None:
        rng = random.Random(0x525A31)
        calls = []
        for _ in range(20000):
            packets = b""
            for _ in range(rng.randrange(5)):
                tag = rng.choice([0, 1, 2, 126, 127, 128, 129, 254, 255])
                packets += bytes([tag]) + rng.randbytes(tag + 1 if tag < 128 else 1)
            if rng.random() < 0.3:
                packets = packets[: rng.randrange(len(packets) + 1)]
            out, _ = unpack_plainly(packets)
            out = out[: len(out) - rng.choice([0, 0, 0, 0, 1, 3, 130])]
            data = frame(packets, len(out) + rng.choice([0, 0, 0, 0, 0, 1, 2**32, 2**63]), zlib.crc32(out))
            if rng.random() < 0.3:
                at = rng.randrange(20)
                data = data[:at] + rng.randbytes(1) + data[at + 1 :] if rng.random() < 0.7 else data[:at]
            calls.append((data, max(0, len(out) + rng.choice([0, 0, 0, 1, 500, -1, -200]))))
        found = set()
        for (data, room), result in zip(calls, self.call(1, calls)):
            self.assertEqual(result, decompress_plainly(data, room), f"for {data!r} and {room} bytes of room")
            found.add(result[0])
        self.assertEqual(found, {rb.RX_OK, rb.RX_ERR_OUTPUT_TOO_SMALL, rb.RX_ERR_CORRUPT_STREAM})

    def test_xor_copy_writes_only_what_it_should(self) -> None:
        lib = rb.RattleXGuardedRleDemo().lib
        src, mask = array.array("Q", range(100, 116)), 0xF0F0_0000_1234_5678
        for count in range(17):
            for room in range(17):
                dst = array.array("Q", [7] * 16)
                status = lib.rx_guarded_u64_xor_copy(src.buffer_info()[0], count, dst.buffer_info()[0], room, mask)
                self.assertEqual(status, rb.RX_OK if count <= room else rb.RX_ERR_OUTPUT_TOO_SMALL)
                copied = count if count <= room else 0
                self.assertEqual(list(dst), [word ^ mask for word in src[:copied]] + [7] * (16 - copied))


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

            # Bytes need no alignment
            odd = bytearray(len(raw) + 1)
            self.assertEqual(self.bridge.decompress_into(memoryview(b"." + comp)[1:], memoryview(odd)[1:]), len(raw))
            self.assertEqual(odd[1:], raw)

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

    def test_a_view_is_of_no_use_after_its_context(self) -> None:
        # Its address may belong to something else by then
        for pin in (rb.pin_readonly_buffer, rb.pin_writable_buffer):
            for size in (0, 64):
                buf = bytearray(size)
                with pin(buf) as (_addr, _nbytes, view):
                    self.assertEqual(view.nbytes, size)
                with self.assertRaises(ValueError):
                    view.tobytes()

    def test_asm004_no_other_thread_runs_during_a_call(self) -> None:
        src = bytearray(b"RattleX!" * (1 << 20))
        dst = bytearray(self.bridge.lib.rx_guarded_compress_bound(len(src)))
        turns = [0]
        done = threading.Event()

        def take_turns() -> None:
            while not done.is_set():
                turns[0] += 1
                time.sleep(0)  # Lets the main thread go on

        other = threading.Thread(target=take_turns, daemon=True)
        interval = sys.getswitchinterval()
        sys.setswitchinterval(60)  # Or Python might switch threads just before or after the call
        try:
            other.start()
            while turns[0] < 10:
                time.sleep(0.001)
            before = turns[0]
            self.bridge.compress_into(src, dst)
            during = turns[0] - before
            time.sleep(0.05)
            self.assertGreater(turns[0], before, "the other thread had stopped")
        finally:
            done.set()
            sys.setswitchinterval(interval)
            other.join()
        self.assertEqual(during, 0, "another thread ran during the call, and could have changed its buffers")

    def test_refuses_a_python_without_the_global_lock(self) -> None:
        with mock.patch.object(sys, "_is_gil_enabled", lambda: False, create=True):
            with self.assertRaises(RuntimeError):
                rb.RattleXGuardedRleDemo(self.bridge.so_path)

    def test_library_is_built_where_only_this_user_can_write(self) -> None:
        first, second = rb.build_guarded_so(), rb.build_guarded_so()
        self.assertNotEqual(first.parent, second.parent, "the directory's name can be known beforehand")
        for directory in (first.parent, second.parent):
            status = directory.stat()
            self.assertEqual((status.st_uid, status.st_mode & 0o777), (os.getuid(), 0o700))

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
both = (lib.rx_guarded_compress, lib.rx_guarded_decompress)
for call in both:
    assert call(0, 64, scratch_addr, 256, out_addr) == rb.RX_ERR_NULL_PTR
    assert call(scratch_addr, 64, 0, 256, out_addr) == rb.RX_ERR_NULL_PTR
    assert call(scratch_addr, 64, scratch_addr + 512, 256, 0) == rb.RX_ERR_NULL_PTR
assert lib.rx_guarded_u64_xor_copy(0, 4, dst_u64, 4, 0) == rb.RX_ERR_NULL_PTR

# 3. Misaligned pointers for align=8 typed slice & out_len_ptr -> RX_ERR_MISALIGNED (-2)
for delta in (1, 2, 3, 4, 5, 6, 7):
    assert lib.rx_guarded_u64_xor_copy(src_u64 + delta, 4, dst_u64, 4, 0) == rb.RX_ERR_MISALIGNED
    assert lib.rx_guarded_u64_xor_copy(src_u64, 4, dst_u64 + delta, 4, 0) == rb.RX_ERR_MISALIGNED
    for call in both:
        assert call(scratch_addr, 16, scratch_addr + 512, 256, out_addr + delta) == rb.RX_ERR_MISALIGNED

# 4. Byte-length overflow (u64::MAX, u64::MAX // 8 + 1) -> RX_ERR_LEN_OVERFLOW (-3)
assert lib.rx_guarded_u64_xor_copy(src_u64, u64_max, dst_u64, 16, 0) == rb.RX_ERR_LEN_OVERFLOW
assert lib.rx_guarded_u64_xor_copy(src_u64, (u64_max // 8) + 1, dst_u64, 16, 0) == rb.RX_ERR_LEN_OVERFLOW
assert lib.rx_guarded_u64_xor_copy(src_u64, 4, dst_u64, (u64_max // 8) + 1, 0) == rb.RX_ERR_LEN_OVERFLOW

# 5. Address wraparound -> RX_ERR_ADDR_WRAP (-4)
for call in both:
    assert call(u64_max, 1, scratch_addr, 256, out_addr) == rb.RX_ERR_ADDR_WRAP
    assert call(scratch_addr, 16, u64_max - 10, 32, out_addr) == rb.RX_ERR_ADDR_WRAP
assert lib.rx_guarded_u64_xor_copy(u64_max - 7, 2, dst_u64, 4, 0) == rb.RX_ERR_ADDR_WRAP

# 6. Overlapping buffers (identical, partial, out_len overlapping src or dst) -> RX_ERR_OVERLAP (-5)
words = (ctypes.c_uint64 * 64)()
word = [ctypes.addressof(words) + 8 * i for i in range(64)]
for call in both:
    assert call(scratch_addr, 64, scratch_addr, 128, out_addr) == rb.RX_ERR_OVERLAP
    assert call(scratch_addr, 64, scratch_addr + 63, 128, out_addr) == rb.RX_ERR_OVERLAP
    for slot in (word[8], word[15], word[32], word[63]):
        assert call(word[8], 64, word[32], 256, slot) == rb.RX_ERR_OVERLAP
    for slot in (word[7], word[16], word[31]):  # Right beside them, which is fine
        assert call(word[8], 64, word[32], 256, slot) in (rb.RX_OK, rb.RX_ERR_CORRUPT_STREAM)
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
