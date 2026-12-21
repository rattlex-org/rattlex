// RattleX Frozen Micro-Task Specification: P1-02a (Pure Tainted Slice Guard Validator)
// Protected by SPEC_LOCK.sha256 (Track-1 RFC required to modify).
// Target-independent per RFC-0001.
// Budget target: <= 150 LOC implementation + proof, < 5s check, single 5-hour $20 AI quota.

module P1_02a_TaintedSliceGuardSpec

enum GuardError {
    NullPointer,
    MisalignedPointer,
    ByteLengthOverflow,
    AddressWraparound,
    OverlappingBuffers,
}

struct RawTaintedSlice {
    ptr: u64,
    elem_count: u64,
    elem_size: u64,
    align: u64,
}

struct VerifiedSliceDesc {
    ptr: u64,
    elem_count: u64,
    byte_len: u64,
}

predicate valid_slice_desc(r: RawTaintedSlice, v: VerifiedSliceDesc) :=
    r.elem_size > 0u64
    && is_power_of_two(r.align)
    && v.ptr == r.ptr
    && v.elem_count == r.elem_count
    && v.byte_len == r.elem_count * r.elem_size
    && (r.elem_count == 0u64 || (
        v.ptr != 0u64
        && (v.ptr % r.align == 0u64)
        && v.ptr <= 0xFFFF_FFFF_FFFF_FFFFu64 - v.byte_len
    ));

spec fn validate_slice(r: RawTaintedSlice) -> Result<VerifiedSliceDesc, GuardError>
    requires r.elem_size > 0u64 && is_power_of_two(r.align)
    ensures match result {
        Ok(v) => valid_slice_desc(r, v),
        Err(GuardError.NullPointer) => r.elem_count > 0u64 && r.ptr == 0u64,
        Err(GuardError.MisalignedPointer) => r.elem_count > 0u64 && r.ptr != 0u64 && (r.ptr % r.align != 0u64),
        Err(GuardError.ByteLengthOverflow) => r.elem_count > 0xFFFF_FFFF_FFFF_FFFFu64 / r.elem_size,
        Err(GuardError.AddressWraparound) =>
            r.elem_count > 0u64
            && r.elem_count <= 0xFFFF_FFFF_FFFF_FFFFu64 / r.elem_size
            && r.ptr > 0xFFFF_FFFF_FFFF_FFFFu64 - (r.elem_count * r.elem_size),
        Err(GuardError.OverlappingBuffers) => false
    };

// Validate an immutable input slice and a mutable output slice, guaranteeing no byte overlap.
spec fn validate_disjoint_pair(
    src: RawTaintedSlice,
    dst: RawTaintedSlice
) -> Result<(VerifiedSliceDesc, VerifiedSliceDesc), GuardError>
    requires
        src.elem_size > 0u64 && is_power_of_two(src.align)
        && dst.elem_size > 0u64 && is_power_of_two(dst.align)
    ensures match result {
        Ok((vs, vd)) =>
            valid_slice_desc(src, vs)
            && valid_slice_desc(dst, vd)
            && (vs.byte_len == 0u64
                || vd.byte_len == 0u64
                || vs.ptr + vs.byte_len <= vd.ptr
                || vd.ptr + vd.byte_len <= vs.ptr),
        Err(_) => true
    };
