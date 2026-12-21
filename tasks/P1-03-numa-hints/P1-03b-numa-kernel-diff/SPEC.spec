// RattleX Frozen Micro-Task Specification: P1-03b (Linux Kernel Differential Test & Runtime Wrapper)
// Protected by SPEC_LOCK.sha256 (Track-1 RFC required to modify).
// Budget target: <= 140 LOC runtime wrapper + Linux kernel diff test, < 5s check, single 5-hour $20 AI quota.

module P1_03b_NumaKernelDiffSpec

import opaque P1_03a_NumaSyscallModelSpec

// Differential test contract comparing real Linux `mbind` execution against P1-03a model:
contract NumaKernelDiffAcceptance {
    requires:
        running_on_linux_kernel;

    ensures:
        // 1. Pre-call and post-call byte checksum of mapped buffer are identical across all test cases.
        forall tc in test_cases: sha256(buf_after(tc)) == sha256(buf_before(tc))
        // 2. Unaligned addr/len returns Err(InvalidRange) BEFORE issuing raw syscall.
        && unaligned_rejected_in_userspace
        // 3. Container / seccomp EPERM or ENOSYS maps cleanly to Err(PermissionDenied | Unsupported)
        //    without aborting or mutating buffer bytes.
        && container_denial_graceful_fallback;
}
