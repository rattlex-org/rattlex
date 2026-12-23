# Public Audit Log: Planted Mistakes in the Code That Gate 3 Tests (2026-12-23)

Per [`GOVERNANCE.md`](../../GOVERNANCE.md), this records a Track-1 change to the locked tests of Gate 3. They only refuse more than before, so there is no RFC. It changes nothing in `antt/`, `rattle/` or `x86-model/`, so no bootstrap is needed.

## The problem

The C and Python code that Gate 3 tests has no proof, so what Gate 3 says about it is worth as much as its tests. To see how much that is, 50 mistakes were planted in this code by hand, one at a time. The tests noticed 31.

| Code | Planted | Missed before | Missed now |
| :--- | ---: | ---: | ---: |
| `slice_guard.h` | 20 | 3 | 0 |
| `bitmap64.h` | 6 | 1 | 0 |
| The `mbind` wrapper (`KD-003`) | 10 | 5 | 0 |
| The `safetensors` loader (`KD-004`) | 10 | 9 | 0 |
| `rattlex_bridge.py` (`KD-002`) | 1 | 1 | 0 |
| Vector kernels and the RLE demo | 3 | 0 | 0 |

## The change

- **`safetensors`.** The parser was part of its own locked test. It is now a header, [`safetensors_header.h`](../../runtime/safetensors/safetensors_header.h), written anew after the format's rules. It takes `__metadata__`, has no limit on tensors or the length of names, and refuses what `KD-004` listed. `test_safetensors_mmap.c` tries it at the edges of each rule, and on a sealed file that is mapped read-only. `test_safetensors_parser.py` compares it with a second reader, which leaves JSON to Python, on 60,000 random files, and on two files with each byte of their headers replaced by every other.
- **`mbind`.** The test now sees what the wrapper passes to the kernel, and asks the kernel with `get_mempolicy` which policy each page has. An error that means wrong arguments, such as `EFAULT`, has a result of its own, and a valid hint may not get it.
- **`slice_guard.h` and `bitmap64.h`.** The slice guard is compared with the same checks in 128-bit arithmetic, on about a million slices at the edges of 64-bit arithmetic and a million random pairs.
- **The Python bridge** calls the library with Python's global lock held, and refuses a Python that runs without it. It builds the library in a new private directory. The RLE demo is compared with plain Python code, also with sanitizers.
- **In CI, a kernel that denies `mbind` or file seals now fails Gate 3** (`RATTLEX_REQUIRE_KERNEL`). It used to pass with a notice.

## Found on the way

**The `mbind` wrapper dropped the last of the 64 nodes.** The kernel reads one bit fewer than the size that it is given, so a mask of 64 nodes needs 65 and not 64. A machine with fewer than 64 nodes never shows this.

## More mistakes, made by a script

A script then changed each comparison, number, condition and statement in turn, as in `<` to `<=`:

| Code | Planted | Noticed | Harmless |
| :--- | ---: | ---: | ---: |
| `slice_guard.h` | 110 | 104 | 6 |
| `bitmap64.h` | 52 | 52 | 0 |
| The `mbind` wrapper | 53 | 51 | 2 |
| `safetensors_header.h` | 568 | 540 | 28 |
| The RLE demo | 394 | 382 | 12 |
| Vector kernels | 52 | 44 | 8 |
| **All** | **1,229** | **1,173** | **56** |

Each of the 56 that no test noticed was read by hand, and leaves the code right. Most change a value that is never used, or give the same result in another way. Some make a vector kernel slower, or the RLE demo choose another valid encoding. The two in the `mbind` wrapper matter only to a page size of one byte.

The first run of this script found gaps that the 50 mistakes hadn't, such as a decompressor of the RLE demo without its bounds checks. The tests now cover those too. The numbers above are from the last run.

## Comparison with the official library

The official `safetensors` 0.8.0 for Python read 480,000 random files too. The new parser took 151,631 of them, and the official library took 149,125 of those, with the same tensors. The other 2,506 have half of a surrogate pair in `__metadata__`, such as `\ud800` alone, which the parser skips and the official library refuses. The official library also took 8,944 files that the parser refuses: tensors that aren't aligned, a name that is there twice or is written with a `\`, or space before the first `{`. The library isn't part of Gate 3, since CI installs no packages.

## What it doesn't cover

- **These are still tests, not proofs.** They find what somebody thought of. `KD-001` stays open.
- **Nodes other than 0.** No machine at hand has a second one.
- **Vector kernels on other processors.** A processor without AVX-512 VNNI doesn't run that kernel, and `quant_vnni` says so.
- **BF16.** That part of `quant_vnni` checks an expression in the test itself, since there is no BF16 code yet.
- **Writes without Python's lock**, such as `readinto` in another thread, or by another process that shares the memory. A caller has to prevent these (`ASM-004`).

## Reproduce

```bash
python3 -I scripts/run_c_suites.py --sanitize
python3 -I scripts/run_unittest_guarded.py --root-dir prototypes/ffi_guard_python_demo --min-tests 13 test_adversarial_ffi.py
python3 -I scripts/run_unittest_guarded.py --root-dir verified_libs/safetensors --min-tests 5 test_safetensors_parser.py
```

The scripts that planted the mistakes, and the comparison with the official library, aren't part of the repository.
