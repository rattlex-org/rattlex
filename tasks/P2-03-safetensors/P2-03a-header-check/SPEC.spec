// RattleX Frozen Micro-Task Specification: P2-03a (safetensors Header Check)
// Protected by SPEC_LOCK.sha256 (Track-1 RFC required to modify).
// Target-independent per RFC-0001. RFC-0007 gives the reasons, and examples of files that are accepted and refused.
// `int` is a whole number of any size, so nothing here wraps. `Seq<u8>` is a list of bytes.

module P2_03a_SafetensorsHeaderCheckSpec

const MAX_HEADER_LEN: int = 100_000_000;
const U64_LIMIT: int = 2^64;

// ---- 1. The header, in the notation of RFC 5234, over bytes ----
//
// Text in quotes stands for exactly its bytes, so capital letters matter. DQUOTE is %x22, and BACKSLASH is %x5C.
//
//   header   = "{" ws [ entry *( comma entry ) ws ] "}" *%x20
//   entry    = tensor / metadata
//
//   tensor   = DQUOTE name DQUOTE colon "{" ws
//              DQUOTE "dtype" DQUOTE colon DQUOTE dtype DQUOTE comma
//              DQUOTE "shape" DQUOTE colon "[" ws [ number *( comma number ) ws ] "]" comma
//              DQUOTE "data_offsets" DQUOTE colon "[" ws number comma number ws "]" ws "}"
//   dtype    = one of the names in section 2
//   number   = "0" / ( %x31-39 *%x30-39 )             ; below U64_LIMIT
//   name     = *char                                  ; not `__metadata__`, and it may be empty
//
//   metadata = DQUOTE "__metadata__" DQUOTE colon "{" ws [ pair *( comma pair ) ws ] "}"
//   pair     = string colon string                    ; keys may repeat
//   string   = DQUOTE *( char / escape ) DQUOTE
//   escape   = BACKSLASH ( DQUOTE / BACKSLASH / "/" / "b" / "f" / "n" / "r" / "t" )
//            / BACKSLASH "u" plain                    ; four hex digits that aren't in D800-DFFF
//            / BACKSLASH "u" high BACKSLASH "u" low   ; high is in D800-DBFF, and low in DC00-DFFF
//                                                     ; hex digits may be capital or small
//
//   char     = a character's UTF-8 as RFC 3629 has it, but not DQUOTE, BACKSLASH or a byte below %x20
//
//   comma    = ws "," ws
//   colon    = ws ":" ws
//   ws       = *( %x20 / %x09 / %x0A / %x0D )         ; a space, a tab or a line break
//
// `metadata` comes at most once, in any place among the entries. White space may stand between any two tokens, as in all
// JSON, but not before the first "{", and only spaces after the last "}". A tensor's name has no escapes.

// ---- 2. The types, and the bits of one element ----

enum Dtype {
    BOOL, U8, I8, F8_E5M2, F8_E4M3, F8_E5M2FNUZ, F8_E4M3FNUZ,
    F4, F6_E2M3, F6_E3M2,
    I16, U16, F16, BF16,
    I32, U32, F32,
    C64, F64, I64, U64,
}

spec fn bits(t: Dtype) -> int := match t {
    BOOL | U8 | I8 | F8_E5M2 | F8_E4M3 | F8_E5M2FNUZ | F8_E4M3FNUZ => 8,
    F4 => 4,
    F6_E2M3 | F6_E3M2 => 6,
    I16 | U16 | F16 | BF16 => 16,
    I32 | U32 | F32 => 32,
    C64 | F64 | I64 | U64 => 64,
};

// ---- 3. Which tables are good ----

struct Tensor {
    name: Seq<u8>,
    dtype: Dtype,
    shape: Seq<int>,
    begin: int,       // `data_offsets`, from the first byte after the header
    end: int,
}

// The bits of a tensor. The product is taken from the left, and each step has to stay below U64_LIMIT, as a program with
// 64-bit numbers would find it. So [0, 2^63, 2] is fine, and [2^63, 2, 0] is not.
spec fn total_bits(so_far: int, shape: Seq<int>) -> Option<int> :=
    if |shape| == 0 { Some(so_far) }
    else if so_far * shape[0] >= U64_LIMIT { None }
    else { total_bits(so_far * shape[0], shape[1..]) };

// It is just as long as its type and shape need, in whole bytes.
predicate has_right_size(t: Tensor) :=
    t.begin <= t.end && total_bits(bits(t.dtype), t.shape) == Some(8 * (t.end - t.begin));

// In this order, each tensor starts where the last one ended.
predicate follow_each_other(first: int, ts: Seq<Tensor>, after: int) :=
    if |ts| == 0 { first == after }
    else { ts[0].begin == first && follow_each_other(ts[0].end, ts[1..], after) };

// In some order, they fill all of the data: no gap, no overlap, and nothing after the last one.
predicate fill(ts: Seq<Tensor>, data_len: int) :=
    exists order: Seq<Tensor>. is_permutation(order, ts) && follow_each_other(0, order, data_len);

predicate names_differ(ts: Seq<Tensor>) :=
    forall i j: int. 0 <= i && i < j && j < |ts| ==> ts[i].name != ts[j].name;

// A file of `file_len` bytes, whose first bytes are `bytes`. These hold at least the whole header.
// The data's own bytes don't matter.
predicate accepted(file_len: int, bytes: Seq<u8>) :=
    |bytes| >= 8 && {
        let header_len = little_endian(bytes[0..8]);
        1 <= header_len && header_len <= MAX_HEADER_LEN
        && 8 + header_len <= |bytes|
        && 8 + header_len <= file_len
        && exists ts: Seq<Tensor>.
            bytes[8 .. 8 + header_len] is a `header` whose tensors are `ts`, in this order
            && (forall t in ts. has_right_size(t))
            && names_differ(ts)
            && fill(ts, file_len - 8 - header_len)
    };

// ---- 4. The program ----

// `file_len` is Linux's answer to `lseek(0, 0, SEEK_END)`, and `bytes` is what it then read from the file's start.
spec fn safetensors_check(standard_input: OpenFile) -> u8
    // It only asks for the length, goes back to the start and reads. It writes nothing and opens nothing.
    // At any moment, its calls so far are the first few of these, so it may stop after any of them.
    always calls start this list: lseek(0, 0, SEEK_END), lseek(0, 0, SEEK_SET), and then only read(0, ..)
    ensures match result {
        0 => accepted(file_len, bytes),
        // Whatever the rest of the file is, it isn't accepted. Or the last read gave nothing, so there is no rest.
        1 => (forall rest: Seq<u8>. !accepted(file_len, bytes ++ rest))
            || (the last read asked for bytes and got none && !accepted(file_len, bytes)),
        // The length or the bytes couldn't be had, as from a pipe or a folder.
        2 => an lseek gave an error, or didn't go back to 0, or the last read gave an error,
        _ => false
    };
    // It doesn't say that the program ends: a read may wait for ever, and the system may stop the program.
