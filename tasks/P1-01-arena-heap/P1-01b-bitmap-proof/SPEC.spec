// RattleX Frozen Micro-Task Specification: P1-01b (Pure Bitmap Disjointness Proof)
// Protected by SPEC_LOCK.sha256 (Track-1 RFC required to modify).
// Budget target: <= 180 LOC pure AnTT proofs, < 5s check, single 5-hour $20 AI quota.

module P1_01b_BitmapDisjointnessProof

import opaque P1_01a_BitmapCoreSpec

// Pure mathematical lemmas required to discharge L2 in P1-01 NorthStar.spec:

// 1. Freshly allocated index was not previously allocated and is distinct from every previously live index.
theorem alloc_fresh_disjoint(bm: SlabBitmap64, bm_next: SlabBitmap64, idx: u8)
    requires alloc_slot(bm) == Some((bm_next, idx))
    ensures
        idx < 64
        && !is_allocated(bm, idx)
        && (forall j: u8. j < 64 && is_allocated(bm, j) ==> j != idx);

// 2. Alloc followed immediately by freeing the same index restores the exact original bitmap.
theorem alloc_free_roundtrip(bm: SlabBitmap64, bm_next: SlabBitmap64, idx: u8)
    requires alloc_slot(bm) == Some((bm_next, idx))
    ensures free_slot(bm_next, idx) == Ok(bm);

// 3. Freeing a live slot preserves all other live slots and strictly decreases live_count by 1.
theorem free_preserves_other_slots(bm: SlabBitmap64, bm_next: SlabBitmap64, idx: u8)
    requires free_slot(bm, idx) == Ok(bm_next)
    ensures
        idx < 64
        && !is_allocated(bm_next, idx)
        && (forall j: u8. j < 64 && j != idx ==> is_allocated(bm_next, j) == is_allocated(bm, j))
        && live_count(bm_next) + 1 == live_count(bm);

// 4. Exhaustiveness: alloc_slot returns None iff live_count == 64.
theorem alloc_none_iff_full(bm: SlabBitmap64)
    ensures (alloc_slot(bm) == None) <==> (live_count(bm) == 64);
