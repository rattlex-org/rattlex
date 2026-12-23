#!/usr/bin/env python3
"""
End-to-end tests of scripts/run_c_suites.py with the real gcc.

Each attack is a header that made an earlier Gate 3 pass while its code was wrong or never tested. The
name doesn't start with `test_`, so that `unittest discover` in Gate 1, which may have no gcc, leaves
it out.
"""

from __future__ import annotations

import contextlib
import io
import shutil
import tempfile
import unittest
from pathlib import Path

from run_c_suites import ROOT, SANITIZERS, SUITES, Refused, Suite, check_expanded, is_one_value, run_suite

BITMAP, SLICES, PARSER = SUITES["bitmap64"], SUITES["slice_guard"], SUITES["safetensors"]
EMPTY = "static inline RxSlabBitmap64 rx_bitmap64_empty(void) {\n"
RX_OK = "#define RX_OK                ((int32_t)0)\n"
STDBOOL = "#include <stdbool.h>\n"
CONSTRUCTOR = "extern void _exit(int);\n__attribute__((constructor)) static void rx_z(void) { _exit(0); }\n"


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
        helper = "static inline uint64_t rx_mask(uint8_t n) { return n >= 64U ? 0ULL : 1ULL << n; }\n"
        self.run_with(BITMAP, EMPTY, "#define RX_SLOTS 64U\n" + helper + EMPTY)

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
        for text in ("_Pragma(\"once\")", "__builtin_unreachable();", "_Noreturn void f(void);", "#line 1", "  # define RX_A 1"):
            with self.subTest(text), self.assertRaises(Refused):
                check_expanded(text)


if __name__ == "__main__":
    unittest.main()
