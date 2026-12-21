// RattleX Frozen Micro-Task Specification: P1-02c (Python Zero-Copy Bridge & Adversarial Fuzzing)
// Protected by SPEC_LOCK.sha256 (Track-1 RFC required to modify).
// Budget target: <= 160 LOC Python ctypes/buffer bridge + adversarial fuzz suite, single 5-hour $20 AI quota.

module P1_02c_PythonBridgeSpec

import opaque P1_02b_GuardedExportCodegenSpec

// Behavioral acceptance contract for the Python-to-RattleX .so bridge:
contract PythonZlibBridgeAcceptance {
    requires:
        // Verified zlib (or byte-kernel demo) compiled as shared library via #[export_guarded_c].
        exported_shared_library_available;

    ensures:
        // 1. Round-trip correctness across random payloads (0 bytes .. 4 MiB) via zero-copy memoryview.
        roundtrip_compress_decompress_exact_match
        // 2. Buffer lock held across the FFI call boundary (satisfies ASM-004).
        && python_buffer_pin_held_during_call
        // 3. Adversarial fuzz matrix MUST return negative RX_ERR_* without SIGSEGV/SIGBUS:
        //    - NULL input/output pointers with non-zero length
        //    - Misaligned pointers (for align > 1 typed slices)
        //    - Length overflow (u64::MAX, u64::MAX / elem_size + 1)
        //    - Overlapping src and dst buffers (partial and identical overlap)
        && adversarial_fuzz_zero_crashes;
}
