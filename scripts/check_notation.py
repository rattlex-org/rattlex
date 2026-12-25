"""
Gate 2: keep statements easy to read.

AnTT is known to read some notation otherwise than its rules say, so a text can state something else than
it seems to (antt/docs/soundness-record.md, row E280 and others). Its proof is sound, but nobody reviewed
what it proves. So `rattlex_core` and the goals do without that notation, and without more that misleads:

- Every name from elsewhere is in a list at the top, under its own name: `from native.Nat use mod-lt, ◌+◌`.
- No operators or fixities of their own, `use *`, `open`, `package`, `«names»` or block comments.
- No blocks (`mod`, `module`, `mutual`): a premise of the block would count in statements far below it.
- No names of their own that look like a sum or another term: `1+1` and `n-m` are single names in AnTT.
- No meaning of their own for a sign, for a name that needs no import, or for one in the list at the top. Else
  `⊥` or `Path ℕ 1 0` could be true. `antt tokens` says where each is defined, however it was declared or bound.
- No characters that look like another one, or don't show at all.

This is no complete list. What a statement means is in THEOREM_SIGNATURES.lock and GOALS.lock, as AnTT
understood it. The proofs of programs (Gate 4) may use all notation: their claims are in Rattle.
"""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Callable, Iterator, List, Set, Tuple

from check_assumptions import strip_line_comment

# If a proof needs another character, a maintainer adds it here, unless it looks like one of these or of ASCII
SYMBOLS = frozenset("λ→←↔↦×∙∷≡≢≤⊎⊤⊥¬∃Σℕℤℓ₀₁₂₃₄₅₆₇₈₉◌⦃⦄")

# Only white space and these end a word in AnTT: `delimiters` in antt/tools/words/words.json
DELIMITERS = r'"(),.;@{}«»⦃⦄'
WORD = rf"[^\s{DELIMITERS}]+"
ITEM = rf"(?!\*[\s,]|\*$){WORD}"
IMPORT_RE = re.compile(rf"(?:pub\s+)?from\s+\w+(?:\.\w+)*\s+use\s+({ITEM}(?:\s*,\s*{ITEM})*)\s*")
MODULE_PATH_RE = re.compile(r"^(?:pub )?from [\w.]+(?= use\b)")
MODULE_RE = re.compile(r"(?:pub )?mod [A-Za-z]\w*")

# AnTT's other keywords may be used. test_check_notation.py has them, so that a new one is noticed.
REFUSED_WORDS = {
    **dict.fromkeys(("from", "use"), "an import must be `from some.module use name, ◌+◌`, at the top"),
    **dict.fromkeys(("mod", "module", "mutual"), "no blocks, and no parameters of a module"),
    **dict.fromkeys(("infix", "infixl", "infixr", "open"), "no fixities, and no `open`"),
    "axiom": "no axioms",
}
# A name of letters, whose parts between dashes have two or more; a number; or signs alone
PLAIN_RE = re.compile(r"[^\W\d][\w']*|[^\W\d][\w']+(?:-[^\W\d][\w']+)+|\d[\d_]*|0x[\da-fA-F_]+|[^\w\s]+|_")
# AnTT's syntax: `signs` in words.json, and `λ`. AnTT reserves them, so they always mean the same
SYNTAX = frozenset(("→", "×", ":", "=", "↦", "|", "[", "]", "_", "..", "λ"))
# Names that need no import, with those of antt-elab's prelude/Prim.antt. `ℕ` and `ℤ` do, but look as fixed
BUILT_IN = frozenset(
    "⊥ Path Id refl J J' Unit tt absurd Dec Discrete yes no IsProp IsSet IsContr Fiber Equiv "
    "tr squash₁ ∥∥₁_rec ℕ ℤ".split()
)
ANYWHERE = {  # In imports and in Lib.antt too
    r"\{-|-\}|/-|-/": "no block comments",
    r"[«»]": "no names in `«»`",
    rf"(?<![^\s{DELIMITERS}])package(?![^\s{DELIMITERS}])": "no paths through `package`",
}


def statements(text: str) -> Iterator[Tuple[int, str]]:
    """Split a text into the parts that begin in the first column, without line comments."""
    first, part = 0, ""
    for number, line in enumerate(text.split("\n"), 1):
        code = strip_line_comment(line, "--").rstrip()
        if part and code and not code[0].isspace():
            yield first, part
            part = ""
        if code:
            first = first if part else number
            part += code + "\n"
    if part:
        yield first, part


def check_characters(text: str) -> Iterator[Tuple[int, str]]:
    for number, line in enumerate(text.split("\n"), 1):
        hidden = {ch for ch in line if unicodedata.category(ch)[0] == "C" or unicodedata.category(ch) in ("Zl", "Zp")}
        unknown = {ch for ch in strip_line_comment(line, "--") if ord(ch) > 126} - SYMBOLS - hidden
        for ch in sorted(hidden):
            yield number, f"U+{ord(ch):04X} doesn't show"
        for ch in sorted(unknown):
            yield number, f"`{ch}` (U+{ord(ch):04X}) isn't in SYMBOLS of check_notation.py"


def check_statement(part: str, libraries: List[str], imported: Set[str]) -> Iterator[str]:
    """Check a statement that is no import."""
    words = set(re.findall(WORD, part))
    for why in dict.fromkeys(REFUSED_WORDS[word] for word in sorted(words & set(REFUSED_WORDS))):
        yield why
    for word in sorted(words - imported):
        if "◌" in word:
            yield "no operators of its own; use imported ones as in `a + b`"
        elif not PLAIN_RE.fullmatch(word):
            yield f"`{word}` is a single name in AnTT: put spaces around its signs, or name it otherwise"
    if any("◌" in word for word in words & imported):
        yield "use an operator as in `a + b`, and not by its name"
    names = "|".join(map(re.escape, libraries))
    if re.search(rf"(?<![^\s{DELIMITERS}])(?:{names})\s*\.", part):
        yield "no paths through a library: import the name at the top"


def check_text(text: str, libraries: List[str], names_modules: bool = False) -> List[Tuple[int, str]]:
    """List what is refused, with the line at which its statement begins."""
    found = list(check_characters(text))
    imported: Set[str] = set()
    for number, part in statements(text):
        found += [(number, why) for pattern, why in ANYWHERE.items() if re.search(pattern, part)]
        imports = IMPORT_RE.fullmatch(part)
        if names_modules:
            if not MODULE_RE.fullmatch(part.rstrip("\n")):
                found.append((number, "Lib.antt may only have lines such as `pub mod Name`"))
        elif imports:
            imported.update(re.findall(WORD, imports[1]))
        else:
            found += [(number, why) for why in check_statement(part, libraries, imported)]
    return found


def check_meanings(text: str, tokens: List[dict], where: Callable[[dict], str]) -> Iterator[Tuple[int, str]]:
    """Refuse a name with a meaning of its own. `tokens` is from `antt tokens`; `where` is in check_library()."""
    imports = [match[1] for _, part in statements(text) if (match := IMPORT_RE.fullmatch(part))]
    imported = {name for names in imports for word in re.findall(WORD, names) for name in word.split("◌")}
    words = {}
    for number, line in enumerate(text.split("\n"), 1):
        line = MODULE_PATH_RE.sub(lambda path: " " * len(path[0]), line)  # `Path` in it names a module
        code = strip_line_comment(line, "--")
        words.update({(number, word.start() + 1): word[0] for word in re.finditer(WORD, code)})
    # AnTT lists what it takes for a name, but not all: the name in `f {x = 1}` is missing. So a name counts if
    # it is in the list or in the text, and has to be in both
    definitions = {}
    for token in tokens:
        if token["token"]["kind"] != "comment":
            place = (token["line"], token["column"])
            words[place] = token["token"]["text"]
            definitions[place] = set(map(where, token["definitions"]))
    for place, name in sorted(words.items()):
        fixed = name in BUILT_IN or not re.search(r"\w", name)
        if name in SYNTAX or "◌" in name or not fixed and name not in imported:
            continue
        places = definitions.get(place, set())
        if "file" in places or fixed and "library" in places:
            yield place[0], f"`{name}` may not have a meaning of its own"
        elif not places and name != "←":  # `rw` takes this one as a mark, and not as a name
            yield place[0], f"AnTT doesn't say what `{name}` means here"


def check_library(folder: Path, given: Path, tokens_of: Callable[[str], List[dict]], skip: str = "") -> List[str]:
    """
    Check all texts of a library but `skip`. Only AnTT's prelude and the libraries in `given` may say what a sign
    means. `tokens_of` runs `antt tokens` in `folder` on one of the texts.
    """
    project = json.loads((folder / "antt-project.json").read_text(encoding="utf-8"))
    libraries = [project["name"], *project.get("mounts", {}), "Prim"]
    source = (folder / "src").resolve()

    errors = []
    for path in sorted(source.rglob("*.antt")):

        def where(place: dict) -> str:
            file = (folder / place["file"]).resolve()
            if place["in"] == "prelude" or place["in"] == "file" and given.resolve() in file.parents:
                return "given"
            return "library" if place["in"] == "file" and file != path else "file"

        name = path.relative_to(source.parent).as_posix()
        if name != skip:
            text = path.read_bytes().decode("utf-8")  # read_text() would take U+000D for the end of a line
            found = check_text(text, libraries, name == "src/Lib.antt")
            found += check_meanings(text, tokens_of(name), where)
            errors += [f"{name}:{number}: {problem}" for number, problem in dict.fromkeys(found)]
    return errors
