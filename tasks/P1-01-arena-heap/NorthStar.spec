// RattleX Frozen Top-Level Reduction Specification: P1-01 Arena Heap
// Protected by SPEC_LOCK.sha256 (Track-1 RFC required to modify).
// Target-independent per RFC-0001.

module P1_01_NorthStarSpec

// Logical properties composed to establish the full P1-01 goal:
//   L1 (P1-01a): Executable 64-slot bitmap allocator core satisfies basic functional tests.
//   L2 (P1-01b): Bitmap alloc/free preserves slot disjointness and active-count invariants.
//   L3 (P1-01c): Slot index refinement to aligned Segment addresses preserves
//                disjointness, alignment (2^k), and containment within [base, base + seg_size).
//   L4 (P1-01d): Attribute-partitioned OS segment reservation bounds total process VMAs
//                (< 4096 VMAs across > 128 GiB mixed zeroed/uninit allocation cycles).

contract ArenaHeapTopLevelGoal {
    requires:
        // Segment size is a power-of-two multiple of TargetMachine::PageSize (e.g. 32 MiB)
        seg_size >= 32 * 1024 * 1024
        && is_power_of_two(seg_size)
        && seg_size % TargetMachine.PageSize == 0;

    ensures:
        // 1. Pairwise disjointness of all live allocations
        forall a, b in live_allocs: a.id != b.id ==> disjoint(a.range, b.range)
        // 2. Alignment satisfaction
        && forall a in live_allocs: a.ptr % a.align == 0
        // 3. Containment within OS-reserved segments of matching memory attribute class
        && forall a in live_allocs: exists seg in segments[a.attr_class]: contains(seg.range, a.range)
        // 4. VMA upper bound under bounded live working set W (one VMA per attribute segment)
        && vma_count(segments) <= total_segments(segments);
}

// Reduction decomposition (to be discharged by P1-01a..P1-01d):
//   P1_01a_BitmapCoreSpec
//   && P1_01b_BitmapDisjointnessProof
//   && P1_01c_SegmentAddressRefinementProof
//   && P1_01d_OsSegmentAndVmaBound
//   ==> ArenaHeapTopLevelGoal
