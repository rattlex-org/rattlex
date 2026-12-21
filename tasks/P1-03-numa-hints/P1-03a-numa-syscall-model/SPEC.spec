// RattleX Frozen Micro-Task Specification: P1-03a (NUMA Syscall Whitelist Formal Model)
// Protected by SPEC_LOCK.sha256 (Track-1 RFC required to modify).
// Target-independent wrapper contract per RFC-0001; Linux x86-64 binding under models/linux_syscalls/.
// Budget target: <= 120 LOC formal model + identity theorem, < 5s check, single 5-hour $20 AI quota.

module P1_03a_NumaSyscallModelSpec

enum NumaMode {
    Default,
    Preferred,
    Bind,
    Interleave,
}

enum NumaError {
    InvalidRange,
    InvalidMask,
    PermissionDenied,
    Unsupported,
}

struct NumaRange {
    addr: u64,
    len: u64,
}

// Allowed whitelist predicate: range must be page-aligned and non-wrapping.
predicate valid_numa_range(r: NumaRange, page_size: u64) :=
    is_power_of_two(page_size)
    && r.len > 0u64
    && (r.addr % page_size == 0u64)
    && (r.len % page_size == 0u64)
    && r.addr <= 0xFFFF_FFFF_FFFF_FFFFu64 - r.len;

// Formal state transition model for restricted mbind(addr, len, mode, nodemask, maxnode, flags=0).
// ASSUME_ID(ASM-003)
spec fn model_apply_numa_hint(
    mem: MemoryState,
    r: NumaRange,
    mode: NumaMode,
    nodemask: u64,
    page_size: u64
) -> (MemoryState, Result<(), NumaError>)
    requires is_power_of_two(page_size)
    ensures
        // Functional memory state is strictly invariant regardless of Ok or Err outcome.
        result.0 == mem
        && (!valid_numa_range(r, page_size) ==> result.1 == Err(NumaError.InvalidRange))
        && (valid_numa_range(r, page_size) && nodemask == 0u64 && mode != NumaMode.Default
            ==> result.1 == Err(NumaError.InvalidMask));

theorem numa_hint_preserves_memory_state(
    mem: MemoryState,
    r: NumaRange,
    mode: NumaMode,
    nodemask: u64,
    page_size: u64
)
    requires is_power_of_two(page_size)
    ensures model_apply_numa_hint(mem, r, mode, nodemask, page_size).0 == mem;
