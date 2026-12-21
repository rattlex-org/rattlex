// RattleX Frozen Micro-Task Specification: P1-01a (64-Slot Bitmap Core)
// Protected by SPEC_LOCK.sha256 (Track-1 RFC required to modify).
// Budget target: <= 200 LOC output, < 5s verification, single 5-hour $20 AI quota.

module P1_01a_BitmapCoreSpec

// A fixed-capacity 64-slot slab bitmap.
// Bit i == 1 means slot i is allocated (live); bit i == 0 means slot i is free.
struct SlabBitmap64 {
    bits: u64,
}

spec fn empty() -> SlabBitmap64
    ensures result.bits == 0;

spec fn is_allocated(bm: SlabBitmap64, idx: u8) -> bool
    requires idx < 64
    ensures result == (((bm.bits >> idx) & 1u64) != 0u64);

spec fn live_count(bm: SlabBitmap64) -> u8
    ensures result == popcount_u64(bm.bits) && result <= 64;

// Allocate one free slot (lowest free bit index).
// Returns None iff all 64 slots are already allocated (bits == u64::MAX).
spec fn alloc_slot(bm: SlabBitmap64) -> Option<(SlabBitmap64, u8)>
    ensures match result {
        None => bm.bits == 0xFFFF_FFFF_FFFF_FFFFu64,
        Some((bm_next, idx)) =>
            idx < 64
            && !is_allocated(bm, idx)
            && is_allocated(bm_next, idx)
            && (forall j: u8. j < 64 && j != idx ==> is_allocated(bm_next, j) == is_allocated(bm, j))
            && live_count(bm_next) == live_count(bm) + 1
    };

// Free a previously allocated slot.
// Must reject freeing an already-free slot (double-free defense) or out-of-range index.
spec fn free_slot(bm: SlabBitmap64, idx: u8) -> Result<SlabBitmap64, FreeError>
    ensures match result {
        Err(FreeError.OutOfRange) => idx >= 64,
        Err(FreeError.DoubleFree) => idx < 64 && !is_allocated(bm, idx),
        Ok(bm_next) =>
            idx < 64
            && is_allocated(bm, idx)
            && !is_allocated(bm_next, idx)
            && (forall j: u8. j < 64 && j != idx ==> is_allocated(bm_next, j) == is_allocated(bm, j))
            && live_count(bm_next) == live_count(bm) - 1
    };
