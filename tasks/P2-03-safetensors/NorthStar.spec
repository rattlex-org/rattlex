// RattleX Frozen Top-Level Reduction Specification: P2-03 safetensors Weights
// Protected by SPEC_LOCK.sha256 (Track-1 RFC required to modify).
// Target-independent per RFC-0001.

module P2_03_NorthStarSpec

// Logical properties composed to establish the full P2-03 goal:
//   L1 (P2-03a): A program checks a file's header. It accepts a file only if the header is well formed and its tensors
//                fill the file's data exactly, with no gap and no overlap, under names that all differ (RFC-0007).
//   L2:          A caller gets a view of each tensor of an accepted file, without a copy. It needs P2-01's read-only
//                mapping. A later RFC splits this part into tasks and freezes their specifications.

contract SafetensorsLoaderGoal {
    ensures:
        // 1. No tensor is handed out from a file that P2-03a doesn't accept.
        tensor_is_handed_out ==> P2_03a.accepted(file_len, bytes)
        // 2. Each view is just the tensor's bytes, so it stays inside the file.
        && view(t) == file[8 + header_len + t.begin .. 8 + header_len + t.end];
}
