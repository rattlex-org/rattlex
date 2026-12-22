# Copyright 2026 The RattleX Contributors
# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""
P1-02c Prototype: Zero-copy Python ctypes / Buffer Protocol bridge to an unverified C RLE
(`RXZ1`) FFI-guard demo (`runtime/ffi_guard/guarded_rle_demo.c`).

NOTE: This is a C prototype exercising `runtime/ffi_guard/slice_guard.h` and `ASM-004`
Python `memoryview` buffer pinning—NOT formally verified `zlib`. Real `.rt` bindings for
`rattle/examples/zlib` await bootstrapping the `rattle` compiler (`Issue #2`).
"""

from __future__ import annotations

import ctypes
import os
import pathlib
import subprocess
import tempfile
from contextlib import contextmanager
from typing import Iterator, Tuple

RX_OK = 0
RX_ERR_NULL_PTR = -1
RX_ERR_MISALIGNED = -2
RX_ERR_LEN_OVERFLOW = -3
RX_ERR_ADDR_WRAP = -4
RX_ERR_OVERLAP = -5
RX_ERR_INVALID_META = -6
RX_ERR_OUTPUT_TOO_SMALL = -7
RX_ERR_CORRUPT_STREAM = -8


class GuardedFFIError(RuntimeError):
    def __init__(self, code: int, op: str) -> None:
        super().__init__(f"RattleX guarded FFI {op} failed with RX_ERR code {code}")
        self.code = code
        self.op = op


def _repo_root() -> pathlib.Path:
    return pathlib.Path(__file__).resolve().parents[2]


def build_guarded_so(out_dir: pathlib.Path | None = None) -> pathlib.Path:
    """Compile runtime/ffi_guard/guarded_rle_demo.c as a shared library (.so)."""
    root = _repo_root()
    src = root / "runtime" / "ffi_guard" / "guarded_rle_demo.c"
    inc = root / "runtime" / "ffi_guard"
    if out_dir is None:
        out_dir = pathlib.Path(tempfile.gettempdir()) / "rattlex_ffi_guard_build"
    out_dir.mkdir(parents=True, exist_ok=True)
    so_path = out_dir / "lib_rattlex_guarded_rle_demo.so"

    need_build = (
        not so_path.exists()
        or so_path.stat().st_mtime < src.stat().st_mtime
        or so_path.stat().st_mtime < (inc / "slice_guard.h").stat().st_mtime
    )
    if need_build:
        tmp_so = out_dir / f".tmp_{os.getpid()}_lib_rattlex_guarded_rle_demo.so"
        cmd = [
            "gcc",
            "-O2",
            "-shared",
            "-fPIC",
            "-Wall",
            "-Wextra",
            "-Werror",
            f"-I{inc}",
            str(src),
            "-o",
            str(tmp_so),
        ]
        subprocess.run(cmd, check=True)
        os.replace(tmp_so, so_path)
    return so_path


@contextmanager
def pin_readonly_buffer(obj: object) -> Iterator[Tuple[int, int, memoryview]]:
    """Pin a contiguous read-only buffer via Python's Buffer Protocol (ASM-004)."""
    mv = memoryview(obj)
    try:
        if not mv.c_contiguous:
            raise ValueError("buffer must be C-contiguous for zero-copy FFI")
        byte_view = mv.cast("B")
        try:
            nbytes = byte_view.nbytes
            if nbytes == 0:
                yield 0, 0, byte_view
            else:
                buf_type = ctypes.c_char * nbytes
                if byte_view.readonly:
                    # ctypes.from_buffer refuses readonly views; use CPython Py_buffer address safely via PyObject_GetBuffer
                    addr = _readonly_buffer_address(byte_view)
                else:
                    addr = ctypes.addressof(buf_type.from_buffer(byte_view))
                yield addr, nbytes, byte_view
        finally:
            byte_view.release()
    finally:
        mv.release()


@contextmanager
def pin_writable_buffer(obj: object) -> Iterator[Tuple[int, int, memoryview]]:
    """Pin a contiguous writable buffer via Python's Buffer Protocol (ASM-004)."""
    mv = memoryview(obj)
    try:
        if mv.readonly or not mv.c_contiguous:
            raise ValueError("buffer must be writable and C-contiguous")
        byte_view = mv.cast("B")
        try:
            nbytes = byte_view.nbytes
            if nbytes == 0:
                yield 0, 0, byte_view
            else:
                addr = ctypes.addressof((ctypes.c_char * nbytes).from_buffer(byte_view))
                yield addr, nbytes, byte_view
        finally:
            byte_view.release()
    finally:
        mv.release()


class _PyBuffer(ctypes.Structure):
    _fields_ = [
        ("buf", ctypes.c_void_p),
        ("obj", ctypes.py_object),
        ("len", ctypes.c_ssize_t),
        ("itemsize", ctypes.c_ssize_t),
        ("readonly", ctypes.c_int),
        ("ndim", ctypes.c_int),
        ("format", ctypes.c_char_p),
        ("shape", ctypes.POINTER(ctypes.c_ssize_t)),
        ("strides", ctypes.POINTER(ctypes.c_ssize_t)),
        ("suboffsets", ctypes.POINTER(ctypes.c_ssize_t)),
        ("internal", ctypes.c_void_p),
    ]


_PyObject_GetBuffer = ctypes.pythonapi.PyObject_GetBuffer
_PyObject_GetBuffer.argtypes = [ctypes.py_object, ctypes.POINTER(_PyBuffer), ctypes.c_int]
_PyObject_GetBuffer.restype = ctypes.c_int
_PyBuffer_Release = ctypes.pythonapi.PyBuffer_Release
_PyBuffer_Release.argtypes = [ctypes.POINTER(_PyBuffer)]
_PyBuffer_Release.restype = None


def _readonly_buffer_address(mv: memoryview) -> int:
    """Obtain the raw pinned address of a read-only memoryview while `mv` stays alive."""
    pb = _PyBuffer()
    if _PyObject_GetBuffer(mv, ctypes.byref(pb), 0) != 0:
        raise BufferError("failed to acquire read-only Py_buffer")
    try:
        return int(pb.buf or 0)
    finally:
        _PyBuffer_Release(ctypes.byref(pb))


class RattleXGuardedRleDemo:
    """Zero-copy Python wrapper around the unverified C RLE prototype `lib_rattlex_guarded_rle_demo.so`."""

    def __init__(self, so_path: pathlib.Path | None = None) -> None:
        self.so_path = so_path or build_guarded_so()
        self.lib = ctypes.CDLL(str(self.so_path))

        self.lib.rx_guarded_compress_bound.argtypes = [ctypes.c_uint64]
        self.lib.rx_guarded_compress_bound.restype = ctypes.c_uint64

        self.lib.rx_guarded_compress.argtypes = [
            ctypes.c_uint64,
            ctypes.c_uint64,
            ctypes.c_uint64,
            ctypes.c_uint64,
            ctypes.c_uint64,
        ]
        self.lib.rx_guarded_compress.restype = ctypes.c_int32

        self.lib.rx_guarded_decompress.argtypes = [
            ctypes.c_uint64,
            ctypes.c_uint64,
            ctypes.c_uint64,
            ctypes.c_uint64,
            ctypes.c_uint64,
        ]
        self.lib.rx_guarded_decompress.restype = ctypes.c_int32

        self.lib.rx_guarded_u64_xor_copy.argtypes = [
            ctypes.c_uint64,
            ctypes.c_uint64,
            ctypes.c_uint64,
            ctypes.c_uint64,
            ctypes.c_uint64,
        ]
        self.lib.rx_guarded_u64_xor_copy.restype = ctypes.c_int32

    def compress_into(self, src: object, dst: object) -> int:
        out_len = ctypes.c_uint64(0)
        with pin_readonly_buffer(src) as (src_ptr, src_len, _), pin_writable_buffer(dst) as (
            dst_ptr,
            dst_cap,
            _,
        ):
            rc = self.lib.rx_guarded_compress(
                src_ptr, src_len, dst_ptr, dst_cap, ctypes.addressof(out_len)
            )
            if rc != RX_OK:
                raise GuardedFFIError(rc, "compress")
            return int(out_len.value)

    def compress(self, src: object) -> bytes:
        with pin_readonly_buffer(src) as (_, src_len, mv):
            bound = int(self.lib.rx_guarded_compress_bound(src_len))
            dst = bytearray(bound)
            written = self.compress_into(mv, dst)
            return bytes(memoryview(dst)[:written])

    def decompress_into(self, src: object, dst: object) -> int:
        out_len = ctypes.c_uint64(0)
        with pin_readonly_buffer(src) as (src_ptr, src_len, _), pin_writable_buffer(dst) as (
            dst_ptr,
            dst_cap,
            _,
        ):
            rc = self.lib.rx_guarded_decompress(
                src_ptr, src_len, dst_ptr, dst_cap, ctypes.addressof(out_len)
            )
            if rc != RX_OK:
                raise GuardedFFIError(rc, "decompress")
            return int(out_len.value)

    def decompress(self, src: object, expected_max: int) -> bytes:
        dst = bytearray(expected_max)
        written = self.decompress_into(src, dst)
        return bytes(memoryview(dst)[:written])
