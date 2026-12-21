// RattleX Frozen Micro-Task Specification: P1-01c (Segment Address Refinement Proof)
// Protected by SPEC_LOCK.sha256 (Track-1 RFC required to modify).
// Target-independent per RFC-0001.
// Budget target: <= 150 LOC implementation + proof, < 5s check, single 5-hour $20 AI quota.

module P1_01c_SegmentAddressRefinementSpec

struct SegmentLayout {
    base_addr: u64,
    block_size: u64,   // power-of-two, >= 16 bytes
    seg_size: u64,     // == 64 * block_size
}

predicate valid_segment(s: SegmentLayout) :=
    is_power_of_two(s.block_size)
    && s.block_size >= 16u64
    && s.seg_size == 64u64 * s.block_size
    && s.base_addr != 0u64
    && (s.base_addr % s.block_size == 0u64)
    // No u64 wraparound across the entire segment
    && (s.base_addr <= 0xFFFF_FFFF_FFFF_FFFFu64 - s.seg_size);

spec fn slot_ptr(s: SegmentLayout, idx: u8) -> u64
    requires valid_segment(s) && idx < 64
    ensures
        result == s.base_addr + (idx as u64) * s.block_size
        && result >= s.base_addr
        && result + s.block_size <= s.base_addr + s.seg_size
        && (result % s.block_size == 0u64);

// Key refinement theorem: distinct slot indices map to strictly disjoint byte intervals.
theorem distinct_slots_disjoint_ranges(s: SegmentLayout, i: u8, j: u8)
    requires valid_segment(s) && i < 64 && j < 64 && i != j
    ensures
        (slot_ptr(s, i) + s.block_size <= slot_ptr(s, j))
        || (slot_ptr(s, j) + s.block_size <= slot_ptr(s, i));

// Inverse index recovery for O(1) free_ptr lookup inside a segment.
spec fn ptr_to_slot(s: SegmentLayout, ptr: u64) -> Option<u8>
    requires valid_segment(s)
    ensures match result {
        Some(idx) => idx < 64 && slot_ptr(s, idx) == ptr,
        None => forall k: u8. k < 64 ==> slot_ptr(s, k) != ptr
    };
