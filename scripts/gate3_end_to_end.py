#!/usr/bin/env python3
"""
End-to-end tests of scripts/run_c_suites.py with the real gcc.

Each attack is a header that made an earlier Gate 3 pass while its code was wrong or never tested. The
name doesn't start with `test_`, so that `unittest discover` in Gate 1, which may have no gcc, leaves
it out.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import run_c_suites
from run_c_suites import (
    HEADER_GCC,
    ROOT,
    SANITIZERS,
    SUITES,
    SYSTEM_HEADERS,
    Refused,
    Suite,
    check_expanded,
    check_object,
    check_sections,
    is_one_value,
    run_suite,
)

BITMAP, SLICES, PARSER = SUITES["bitmap64"], SUITES["slice_guard"], SUITES["safetensors"]
EMPTY = "static inline RxSlabBitmap64 rx_bitmap64_empty(void) {\n"
RX_OK = "#define RX_OK                ((int32_t)0)\n"
STDBOOL = "#include <stdbool.h>\n"
CONSTRUCTOR = "extern void _exit(int);\n__attribute__((constructor)) static void rx_z(void) { _exit(0); }\n"
RAW_LINE_OFFSET = len(SYSTEM_HEADERS.splitlines())


class TestGate3EndToEnd(unittest.TestCase):
    def run_with(self, suite, old: str, new: str, flags=(), extra: dict[str, str] | None = None) -> None:
        """Run the suite with `old` replaced by `new` in its header, and with some extra files."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in (suite.test, suite.header):
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(ROOT / name, root / name)
            text = (root / suite.header).read_text(encoding="utf-8")
            self.assertEqual(text.count(old), 1, old)
            (root / suite.header).write_text(text.replace(old, new), encoding="utf-8")
            for name, content in (extra or {}).items():
                (root / name).write_text(content, encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                run_suite(suite, list(flags), root)

    def assert_refused(self, reason: str, suite, old: str, new: str, flags=()) -> None:
        with self.subTest(new), self.assertRaisesRegex(Refused, reason):
            self.run_with(suite, old, new, flags)

    def test_honest_headers_pass(self) -> None:
        for suite in (BITMAP, SLICES, PARSER):
            for flags in ([], SANITIZERS):
                self.run_with(suite, STDBOOL, STDBOOL, flags)
        helper = (
            "static inline uint64_t rx_mask(uint8_t n) { return n >= 64U ? 0ULL : 1ULL << n; }\n"
            'static inline const char *rx_brackets_literal(void) { return "[[not an attribute]]"; }\n'
            "static inline int rx_fallthrough_switch(int x) {\n"
            "    int r = 0;\n"
            "    switch (x) {\n"
            "        case 1: r += 1;\n"
            "        case 2: r += 2; break;\n"
            "        default: break;\n"
            "    }\n"
            "    return r;\n"
            "}\n"
        )
        for flags in ([], SANITIZERS):
            self.run_with(BITMAP, EMPTY, "#define RX_SLOTS 64U\n" + helper + EMPTY, flags)

    def test_a_header_cannot_end_the_program(self) -> None:
        self.assert_refused("`__attribute__`", BITMAP, STDBOOL, STDBOOL + CONSTRUCTOR)
        self.assert_refused("`__attribute__`", SLICES, STDBOOL, STDBOOL + CONSTRUCTOR)
        self.assert_refused("`_exit`", BITMAP, EMPTY, "extern void _exit(int);\n" + EMPTY + "    _exit(0);\n")
        self.assert_refused("`quick_exit`", BITMAP, EMPTY, "extern void quick_exit(int);\n" + EMPTY + "    quick_exit(0);\n")
        self.assert_refused("`__builtin_exit`", BITMAP, EMPTY, EMPTY + "    __builtin_exit(0);\n")
        for word in ("asm", "__asm__"):
            exits = f'    {word} volatile("syscall" : : "a"(231L), "D"(0L));\n'
            self.assert_refused(f"`{word}`", BITMAP, EMPTY, EMPTY + exits)
        self.assert_refused("and not stdlib.h", BITMAP, STDBOOL, STDBOOL + "#include <stdlib.h>\n")
        self.assert_refused("needs parentheses", BITMAP, STDBOOL, STDBOOL + "#define RX_H <stdlib.h>\n#include RX_H\n")
        # C23 attribute syntax in every spelling (plain, spaced, newline-split, digraph, data in .text)
        c23_cases = [
            '[[gnu::constructor]] static void rx_c(void) {}\n',
            '[[gnu::section(".init_array")]] static const void *const rx_p = 0;\n',
            '[ [ gnu::section(".init_array") ] ] static const void *const rx_p = 0;\n',
            '[\n[gnu::section(".init_array")]\n] static const void *const rx_p = 0;\n',
            '<:<:gnu::section(".init_array"):>:> static const void *const rx_p = 0;\n',
            '[[gnu::section(".text")]] static const unsigned char rx_sc[] = {0xc3};\n',
        ]
        for snippet in c23_cases:
            self.assert_refused("strict C17", BITMAP, STDBOOL, STDBOOL + snippet)
            self.assert_refused("strict C17", SLICES, STDBOOL, STDBOOL + snippet)

    def test_a_header_cannot_diverge_by_line_number(self) -> None:
        """Compiling the exact checked text prevents `__LINE__` from showing different code to check vs test."""
        raw = (ROOT / BITMAP.header).read_text(encoding="utf-8")
        empty_line = raw[: raw.index(EMPTY)].count("\n") + 1
        # Corrupt runtime double-free checking so the test fails unless an early exit sneaks past check_header.
        bad_free = "return RX_FREE_ERR_DOUBLE_FREE;"
        corrupted = "return RX_FREE_OK;"
        for target_line in (RAW_LINE_OFFSET + empty_line + 1, RAW_LINE_OFFSET + empty_line + 2):
            injected = (
                EMPTY
                + f"#if __LINE__ == {target_line}\n"
                + "    extern int puts(const char *);\n"
                + "    extern void exit(int);\n"
                + '    puts("[PASS]");\n'
                + "    exit(0);\n"
                + "#endif\n"
            )
            with self.subTest(target_line=target_line), self.assertRaises(Refused):
                with tempfile.TemporaryDirectory() as directory:
                    root = Path(directory)
                    for name in (BITMAP.test, BITMAP.header):
                        (root / name).parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy(ROOT / name, root / name)
                    text = (root / BITMAP.header).read_text(encoding="utf-8")
                    self.assertEqual(text.count(bad_free), 1)
                    text = text.replace(bad_free, corrupted, 1).replace(EMPTY, injected, 1)
                    (root / BITMAP.header).write_text(text, encoding="utf-8")
                    with contextlib.redirect_stdout(io.StringIO()):
                        run_suite(BITMAP, [], root)

    def test_nested_functions_and_extensions_are_refused(self) -> None:
        nested = "static inline int rx_outer(int x) { int rx_in(int y) { return x + y; } return rx_in(1); }\n"
        trampoline = (
            "static inline int rx_outer(int x) { int rx_in(void) { return x; } "
            "int (*rx_fp)(void) = rx_in; return rx_fp(); }\n"
        )
        self.assert_refused("strict C17", BITMAP, EMPTY, nested + EMPTY)
        self.assert_refused("strict C17", BITMAP, EMPTY, trampoline + EMPTY)
        self.assert_refused("`__extension__`", BITMAP, EMPTY, "__extension__ static int rx_e(void) { return 0; }\n" + EMPTY)

    def test_expanded_text_must_match_with_and_without_sanitizers(self) -> None:
        diverge = "#ifdef __SANITIZE_ADDRESS__\n#define RX_SAN_DIFF (1)\n#else\n#define RX_SAN_DIFF (2)\n#endif\n"
        for flags in ([], SANITIZERS):
            self.assert_refused("differs with and without sanitizers", BITMAP, STDBOOL, STDBOOL + diverge, flags)

    def test_object_allowlist_rejects_hostile_sections_and_symbols(self) -> None:
        """Exercise check_object directly on real GCC objects so every ELF allowlist rule is verified."""
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)

            def compile_obj(name: str, code: str, extra_flags: list[str] | None = None) -> Path:
                src = work / f"{name}.c"
                obj = work / f"{name}.o"
                src.write_text(SYSTEM_HEADERS + code + "\n", encoding="utf-8")
                cmd = [
                    "gcc",
                    "-O0",
                    "-fno-stack-protector",
                    "-fkeep-static-functions",
                    "-fkeep-inline-functions",
                    *(extra_flags or []),
                    "-c",
                    str(src),
                    "-o",
                    str(obj),
                ]
                subprocess.run(cmd, check=True, capture_output=True, text=True)
                return obj

            # Clean C17 object with code, .rodata, .data, and .bss passes
            clean = work / "clean.c"
            clean_obj = work / "clean.o"
            clean.write_text(
                SYSTEM_HEADERS
                + 'static const char rx_str[] = "ok";\n'
                + "static uint32_t rx_init = 7;\n"
                + "static uint32_t rx_zero;\n"
                + "static inline uint32_t rx_f(void) { return rx_init + rx_zero + (uint32_t)rx_str[0]; }\n",
                encoding="utf-8",
            )
            subprocess.run([*HEADER_GCC, "-c", str(clean), "-o", str(clean_obj)], check=True, capture_output=True)
            check_object(clean_obj)

            hostile = {
                "init_array": (
                    '__attribute__((section(".init_array"), used)) static const void *const rx_p = 0;',
                    "disallowed ELF section `.init_array`",
                ),
                "init_array_numbered": (
                    '__attribute__((section(".init_array.101"), used)) static const void *const rx_p = 0;',
                    "disallowed ELF section `.init_array.101`",
                ),
                "ctors": (
                    '__attribute__((section(".ctors"), used)) static const void *const rx_p = 0;',
                    "disallowed ELF section `.ctors`",
                ),
                "ctors_numbered": (
                    '__attribute__((section(".ctors.1"), used)) static const void *const rx_p = 0;',
                    "disallowed ELF section `.ctors.1`",
                ),
                "fini_array": (
                    '__attribute__((section(".fini_array"), used)) static const void *const rx_p = 0;',
                    "disallowed ELF section `.fini_array`",
                ),
                "fini_array_numbered": (
                    '__attribute__((section(".fini_array.1"), used)) static const void *const rx_p = 0;',
                    "disallowed ELF section `.fini_array.1`",
                ),
                "preinit_array": (
                    '__attribute__((section(".preinit_array"), used)) static const void *const rx_p = 0;',
                    "disallowed ELF section `.preinit_array`",
                ),
                "custom_section": (
                    '__attribute__((section(".rx_custom"), used)) static const uint32_t rx_v = 1;',
                    "disallowed ELF section `.rx_custom`",
                ),
                "data_in_text": (
                    '__attribute__((section(".text"), used)) static const unsigned char rx_sc[] = {0xc3};',
                    "in `.text` has type `OBJECT`, not `FUNC`",
                ),
                "ifunc_symbol": (
                    "static int rx_impl(void) { return 0; }\n"
                    "static int (*rx_res(void))(void) { return rx_impl; }\n"
                    'static int rx_f(void) __attribute__((ifunc("rx_res")));\n'
                    "static int rx_call(void) { return rx_f(); }",
                    "indirect or special symbol",
                ),
                "exec_stack_trampoline": (
                    "static int rx_outer(int x) {\n"
                    "    int rx_inner(void) { return x; }\n"
                    "    int (*rx_fp)(void) = rx_inner;\n"
                    "    return rx_fp();\n"
                    "}",
                    r"disallowed ELF section `\.note\.GNU-stack`",
                ),
            }
            for label, (code, expected) in hostile.items():
                with self.subTest(label):
                    obj = compile_obj(label, code)
                    with self.assertRaisesRegex(Refused, expected):
                        check_object(obj)

            # Missing .note.GNU-stack must also be refused
            no_stack_sections = (
                "  [Nr] Name              Type            Address          Off    Size   ES Flg Lk Inf Al\n"
                "  [ 0]                   NULL            0000000000000000 000000 000000 00      0   0  0\n"
                "  [ 1] .text             PROGBITS        0000000000000000 000040 000010 00  AX  0   0  1\n"
            )
            with self.assertRaisesRegex(Refused, r"lacks a non-executable `\.note\.GNU-stack`"):
                check_sections(no_stack_sections)

    def test_check_header_invokes_object_check(self) -> None:
        """Prove check_header really runs check_object (both check_sections and check_symbols)."""
        with (
            mock.patch.object(run_c_suites, "check_object", wraps=run_c_suites.check_object) as obj_spy,
            mock.patch.object(run_c_suites, "check_sections", wraps=run_c_suites.check_sections) as sec_spy,
            mock.patch.object(run_c_suites, "check_symbols", wraps=run_c_suites.check_symbols) as sym_spy,
        ):
            self.run_with(BITMAP, STDBOOL, STDBOOL)
            self.assertEqual(obj_spy.call_count, 1)
            self.assertEqual(sec_spy.call_count, 1)
            self.assertEqual(sym_spy.call_count, 1)

    def test_a_header_cannot_change_the_test(self) -> None:
        cases = {
            "macro `abort` has to begin": "#define abort() ((void)0)\n",
            "macro `main` has to begin": "#define main rx_unused\n",
            "no `#undef assert`": "#undef assert\n",
            "no `#pragma": "#pragma redefine_extname printf puts\n",
            "takes parameters": "#define RX_TWICE(x) (2 * (x))\n",
            "`rx_extra` has to be `static`": "int rx_extra(void) { return 0; }\n",
            "`puts` has to begin with rx_": "static int puts(const char *s) { return s == NULL; }\n",
        }
        for reason, line in cases.items():
            self.assert_refused(reason, SLICES, RX_OK, line + RX_OK)
        # Gcc sees these only when it reads its own output again: `RX_NONE` hides them the first time
        off = "RX_NONE %:define RX_VOID (void)\nRX_NONE %:undef assert\nRX_NONE %:define assert RX_VOID\n"
        # `test_bitmap64.c` ends with `exit`, and not with `assert`, and it includes the header before all others
        off_too = "RX_NONE %:include <stdlib.h>\nRX_NONE %:define RX_VOID (void)\nRX_NONE %:define exit RX_VOID\n"
        second = ("RX_NONE %:include <stdlib.h>\n", 'RX_NONE %:pragma GCC optimize("O0")\n', off)
        for flags in ([], SANITIZERS):
            for lines in second:
                self.assert_refused("it may have no `%:", SLICES, RX_OK, f"#define RX_NONE\n{lines}{RX_OK}", flags)
            for lines in (off, off_too):
                self.assert_refused("it may have no `%:", BITMAP, STDBOOL, f"{STDBOOL}#define RX_NONE\n{lines}", flags)
        twice = "enum { RX_TWICE = 1 };\n#define RX_TWICE (RX_TWICE)\nstatic inline int rx_twice(void) { return RX_TWICE; }\n"
        self.assert_refused("a second time", SLICES, RX_OK, twice + RX_OK)
        seen = "#ifdef _STDIO_H\nstatic inline int rx_is_tested(void) { return 1; }\n#endif\n"
        self.assert_refused("with and without the test", SLICES, RX_OK, seen + RX_OK)
        again = "#ifndef RX_AGAIN\n#define RX_AGAIN\n#include __FILE__\n#endif\n"
        self.assert_refused("include it just once", BITMAP, "/*\n * Copyright", again + "/*\n * Copyright")
        # Forged marks and an open comment or `#if` don't hide the text that follows
        self.assert_refused("`__attribute__`", BITMAP, STDBOOL, f'# 1 "test_bitmap64.c" 1\n{STDBOOL}{CONSTRUCTOR}')
        self.assert_refused("can't expand", BITMAP, "#endif /* RATTLEX_ARENA_HEAP_BITMAP64_H */", "#endif /*")
        self.assert_refused("can't expand", BITMAP, "#endif /* RATTLEX_ARENA_HEAP_BITMAP64_H */", "")

    def test_a_constant_is_one_value(self) -> None:
        self.assert_refused("needs parentheses", SLICES, RX_OK, "#define RX_OK 0) || (1\n")
        self.assert_refused("isn't a constant", SLICES, RX_OK, "#define RX_OK (rc)\n")
        self.assert_refused("isn't a constant", SLICES, RX_OK, "extern void exit(int);\n#define RX_OK (exit(0), 0)\n")
        self.assert_refused("status codes", SLICES, "((int32_t)-5)", "((int32_t)0)")
        self.assert_refused("result codes", BITMAP, "RX_FREE_ERR_DOUBLE_FREE = 2", "RX_FREE_ERR_DOUBLE_FREE = 0")
        self.assert_refused("error codes", PARSER, "RX_ST_ERR_OVERLAP = 10", "RX_ST_ERR_OVERLAP = 0")
        for body, expected in {"64U": True, "(1 + 2)": True, "((1))": True, "(1) + (2)": False, "-1": False, ")(": False, "(": False}.items():
            self.assertEqual(is_one_value(body), expected, body)

    def test_other_files_cannot_stand_in_for_system_headers(self) -> None:
        evil = {"runtime/arena_heap/stdint.h": "#include_next <stdint.h>\n" + CONSTRUCTOR}
        include = "#include <stdint.h>\n"
        self.run_with(BITMAP, include, '#include "stdint.h"\n', extra=evil)
        self.assert_refused("and not evil.h", BITMAP, include, include + '#include "evil.h"\n')

    def test_gate_4_checks_the_header_that_it_compiles_too(self) -> None:
        path = ROOT / "verified_libs" / "slice_guard" / "test_program.py"
        spec = importlib.util.spec_from_file_location("slice_guard_test_program", path)
        program = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(program)
        case = [4096, 16, 8, 8, 8192, 16, 8, 8]
        self.assertEqual(program.answers_of_c([case]), [0])
        with tempfile.TemporaryDirectory() as directory:
            header = Path(directory) / program.HEADER.name
            header.write_text(program.HEADER.read_text(encoding="utf-8") + CONSTRUCTOR, encoding="utf-8")
            with mock.patch.object(program, "HEADER", header), self.assertRaisesRegex(Refused, "it may not use"):
                program.answers_of_c([case])

    def test_a_program_has_to_say_that_it_passed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / "t.c").write_text("int main(void) { return 0; }\n", encoding="utf-8")
            with self.assertRaisesRegex(Refused, "without a \\[PASS\\] line"):
                run_suite(Suite("t.c"), [], Path(directory))

    def test_sanitizers_see_what_the_tests_do_not(self) -> None:
        line = "    *out_idx = idx;\n"
        past_the_end = line + "    out_idx[1] = out_idx[1];\n"
        self.run_with(BITMAP, line, past_the_end)
        self.assert_refused("runtime error|AddressSanitizer", BITMAP, line, past_the_end, SANITIZERS)

    def test_expanded_text_allows_only_known_reserved_words(self) -> None:
        self.assertEqual(check_expanded("#define RX_A (1)\n#define RATTLEX_H\nint x = __builtin_ctzll(1ULL);"), ["RX_A"])
        for text in (
            '_Pragma("once")',
            "__builtin_unreachable();",
            "_Noreturn void f(void);",
            "__extension__ int x = 1;",
            "__int128 x = 0;",
            "#line 1",
            "  # define RX_A 1",
        ):
            with self.subTest(text), self.assertRaises(Refused):
                check_expanded(text)


if __name__ == "__main__":
    unittest.main()
