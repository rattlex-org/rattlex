// RattleX Frozen Micro-Task Specification: P1-02b (#[export_guarded_c] ABI Wrapper Codegen)
// Protected by SPEC_LOCK.sha256 (Track-1 RFC required to modify).
// Target-independent per RFC-0001 (uses TargetMachine::CallingConv & GuardABI).
// Budget target: <= 200 LOC compiler pass + proof obligation hook, single 5-hour $20 AI quota.

module P1_02b_GuardedExportCodegenSpec

import opaque P1_02a_TaintedSliceGuardSpec

// Standard C ABI status codes emitted by auto-generated guarded wrappers.
const RX_OK: i32 = 0;
const RX_ERR_NULL_PTR: i32 = -1;
const RX_ERR_MISALIGNED: i32 = -2;
const RX_ERR_LEN_OVERFLOW: i32 = -3;
const RX_ERR_ADDR_WRAP: i32 = -4;
const RX_ERR_OVERLAP: i32 = -5;

// Compiler contract for any function annotated with #[export_guarded_c]:
contract GuardedExportEmission {
    requires:
        // Inner function is verified at Tier 1/Tier 2 and takes only scalar + slice parameters.
        inner_fn_verified
        && supported_c_abi_signature(inner_fn);

    ensures:
        // 1. Emits an exported C symbol using TargetMachine.CallingConv.
        exports_c_symbol(wrapper_fn)
        // 2. Wrapper validates all raw pointer/length args via P1_02a before calling inner_fn.
        && wrapper_calls_guard_before_inner(wrapper_fn, inner_fn)
        // 3. On GuardError, wrapper returns the corresponding negative RX_ERR_* code immediately.
        && guard_failure_returns_nonzero_without_calling_inner(wrapper_fn)
        // 4. Inner function verification obligations remain intact (no verification bypass emitted).
        && inner_fn_proof_preserved(inner_fn);
}
