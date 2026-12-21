// RattleX Frozen Top-Level Reduction Specification: P1-02 Guarded .so FFI Boundary
// Protected by SPEC_LOCK.sha256 (Track-1 RFC required to modify).
// Target-independent per RFC-0001. References registered boundary assumption ASM-004 only.

module P1_02_NorthStarSpec

// Logical properties composed to establish the full P1-02 goal:
//   L1 (P1-02a): Pure tainted-slice guard validator proves that returning Ok(...)
//                implies non-null, properly aligned, non-overflowing byte extents,
//                and pairwise disjointness between mutable output and input buffers.
//   L2 (P1-02b): #[export_guarded_c] emits a minimal ABI wrapper invoking L1 before
//                calling the inner Tier-2 verified core without disabling verification.
//   L3 (P1-02c): Python zero-copy ctypes / Buffer Protocol bridge invokes exported
//                verified zlib.so while holding buffer locks (satisfying ASM-004)
//                and passes adversarial malformed-input fuzzing with 0 crashes.

contract GuardedSoBoundaryGoal {
    requires:
        // External caller may pass arbitrary raw integers/pointers (Tainted).
        // ASSUME_ID(ASM-004)
        external_host_holds_buffer_lock_during_call;

    ensures:
        // 1. Any invalid/malformed external input returns a well-defined error code
        //    without executing the inner verified core.
        invalid_tainted_args ==> (abi_return_code != 0)
        // 2. Whenever the inner core is invoked, all of its Tier-2 `requires` preconditions hold.
        && inner_core_invoked ==> inner_requires_satisfied
        // 3. Zero reliance on unverified compiler bypass modes across the core module.
        && inner_core_tier == Tier2;
}
