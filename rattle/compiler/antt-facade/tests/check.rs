// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0
// Modified by RattleX Contributors (2026): fixes taken from Open Rattle (U1-02), see NOTICE; add KD-008 pattern-check tests.

//! A build in three steps: the first states a claim, the second proves it, and the last uses it.

use antt_facade::Error;
use antt_facade::Fields;
use antt_facade::Files;
use antt_facade::Module;
use antt_facade::NO_LOCATION;
use antt_facade::Path;
use antt_facade::Project;
use antt_facade::Term;

const CLAIM: u32 = 0;
const PROOF_FILE: u32 = 1;
const THEOREM: u32 = 2;

fn path(names: &[&str]) -> Path {
    let mut path = Path::default();
    names.iter().for_each(|name| path.push(name));
    path
}

/// Checks `project` in a cache that belongs to this test and step. It gives the first error.
fn check(project: Project, step: &str) -> Result<Vec<u8>, Error> {
    let test = format!(
        "antt-facade-{}-{:?}",
        std::process::id(),
        std::thread::current().id()
    );
    let cache = std::env::temp_dir().join(test).join(step);

    let report = antt_facade::check(project, cache.to_str().unwrap(), 2);
    if report.is_accepted() {
        return Ok(report.interface().to_vec());
    }
    Err(report.error(0))
}

/// Exports `Host.claims.claim = (n : ℕ) → text`.
fn state(text: &str) -> Result<Vec<u8>, Error> {
    let (names, claims) = (path(&["Host", "names"]), path(&["Host", "claims"]));

    let mut files = Files::default();
    let lines = "pub from Prim.Native.Nat use ℕ, ◌+◌, ◌≤◌\n";
    files.add("Lib.antt", lines, NO_LOCATION);

    let mut module = Module::default();
    module.open(names.clone());
    let ty = Term::snippet("Type 0", 0, NO_LOCATION, "");
    let domain = Term::global(names.clone(), "ℕ");
    let claim = Term::pi("n", domain, Term::snippet(text, 8, CLAIM, ""));
    module.define("claim", ty, claim, false, NO_LOCATION);

    let mut project = Project::default();
    project.add_files(&names, files);
    project.add_module(&claims, module);
    project.export(&claims);
    check(project, "claims")
}

/// Exports `library.theorem`, whose proof is in a file that ends with `text`.
fn prove(library: &str, claims: &[u8], text: &str) -> Result<Vec<u8>, Error> {
    let (proofs, theorems) = (path(&[library, "proofs"]), path(&[library, "theorems"]));

    let mut files = Files::default();
    files.add(
        "Lib.antt",
        &format!("from Host.claims use claim\n{text}\n"),
        PROOF_FILE,
    );

    let mut module = Module::default();
    let claim = Term::global(path(&["Host", "claims"]), "claim");
    let proof = Term::global(proofs.clone(), "proof");
    module.define("theorem", claim, proof, true, THEOREM);

    let mut project = Project::default();
    project.add_interface(claims);
    project.add_files(&proofs, files);
    project.add_module(&theorems, module);
    project.export(&theorems);
    check(project, library)
}

/// Restates `First`'s theorem as the claim in `claims`.
fn restate(claims: &[u8], theorem: &[u8]) -> Result<Vec<u8>, Error> {
    let mut module = Module::default();
    let claim = Term::global(path(&["Host", "claims"]), "claim");
    let proof = Term::global(path(&["First", "theorems"]), "theorem");
    module.define("again", claim, proof, true, NO_LOCATION);

    let mut project = Project::default();
    project.add_interface(claims);
    project.add_interface(theorem);
    project.add_module(&path(&["Last"]), module);
    check(project, "last")
}

const BY_OMEGA: &str = "pub proof : claim\nproof = omega";

#[test]
fn accepts_a_true_claim() {
    let claims = state("n ≤ n + 1").unwrap();
    let theorem = prove("First", &claims, BY_OMEGA).unwrap();
    restate(&claims, &theorem).unwrap();
}

#[test]
fn rejects_a_claim_that_became_false() {
    prove("First", &state("n ≤ n + 1").unwrap(), BY_OMEGA).unwrap();

    let error = prove("First", &state("n + 1 ≤ n").unwrap(), BY_OMEGA).unwrap_err();
    assert_eq!(error.location_id(), PROOF_FILE);
}

#[test]
fn places_an_error_within_its_snippet() {
    let error = state("n + m ≤ n").unwrap_err();
    assert_eq!(
        (error.location_id(), error.start(), error.end()),
        (CLAIM, 4, 5)
    );
}

#[test]
fn blames_a_snippet_for_an_open_level() {
    let names = path(&["Host", "names"]);
    let open = || Term::snippet("Unit", 0, CLAIM, "");
    let lowered = Term::apply(Term::global(names.clone(), "Lowered"), open());
    let mut fields = Fields::default();
    fields.push("first", Term::snippet("Unit {0}", 0, PROOF_FILE, ""));
    fields.push("second", open());

    for (body, expected) in [
        (open(), CLAIM),
        (lowered, CLAIM),
        (Term::RecordType(fields), THEOREM),
    ] {
        let mut files = Files::default();
        let lines = "abbrev pub Lowered {κ} : Type κ → Type 0\nLowered _ = Unit {0}\n";
        files.add("Lib.antt", lines, NO_LOCATION);

        let mut module = Module::default();
        module.define("claim", Term::universe_of_body(), body, false, THEOREM);
        let mut project = Project::default();
        project.add_files(&names, files);
        project.add_module(&path(&["Host", "claims"]), module);

        let error = check(project, "levels").unwrap_err();
        assert!(error.message().contains("level open"), "{error:?}");
        assert_eq!(error.location_id(), expected);
    }
}

#[test]
fn reports_a_missing_item_at_the_definition_that_cites_it() {
    let error = prove("First", &state("n ≤ n").unwrap(), "").unwrap_err();
    assert!(error.is_undefined());
    assert_eq!(error.location_id(), THEOREM);
}

#[test]
fn rejects_holes_axioms_and_circular_proofs() {
    let claims = state("n + 1 ≤ n").unwrap();

    for (text, expected) in [
        (
            "pub proof : claim\nproof n = ?",
            "this hole needs `n + 1 ≤ n",
        ),
        ("pub proof : claim\nproof n = {! n !}", "doesn't fit"),
        ("pub proof : claim\nproof = _", "can't infer"),
        ("axiom pub proof : claim", "axiom"),
        ("pub from First.theorems use theorem as proof", "not found"),
    ] {
        // The second check finds the first one's work in the cache.
        for _ in 0..2 {
            let error = prove("First", &claims, text).unwrap_err();
            assert!(error.message().contains(expected), "{error:?}");
            assert_eq!(error.location_id(), PROOF_FILE);
        }
    }
}

#[test]
fn rejects_interfaces_from_different_builds() {
    let claims = state("n ≤ n + 1").unwrap();
    let theorem = prove("First", &claims, BY_OMEGA).unwrap();
    restate(&claims, &theorem).unwrap();

    let error = restate(&state("n + 1 ≤ n").unwrap(), &theorem).unwrap_err();
    assert!(error.message().contains("one build"), "{error:?}");
}

/// Checks `text` as a snippet for a number, in a module that uses a library named `specs`.
fn check_beside(specs: &str, text: &str) -> Result<Vec<u8>, Error> {
    let mut files = Files::default();
    files.add(
        "Lib.antt",
        &format!("pub from Prim.Native.Nat use ℕ\n{specs}\n"),
        NO_LOCATION,
    );

    let library = path(&["Example", "specs"]);
    let number = Term::global(library.clone(), "ℕ");
    let mut module = Module::default();
    module.use_module(library.clone());
    module.define(
        "it",
        number,
        Term::snippet(text, 4, CLAIM, ""),
        false,
        NO_LOCATION,
    );

    let mut project = Project::default();
    project.add_files(&library, files);
    project.add_module(&path(&["Last"]), module);
    check(project, "beside")
}

#[test]
fn a_used_module_brings_in_nothing_but_its_name() {
    check_beside("pub seven : ℕ\nseven = 7", "specs.seven").unwrap();

    for (specs, text) in [
        ("pub seven : ℕ\nseven = 7", "seven"),
        ("pub 42u8 : ℕ\n42u8 = 7", "42u8"),
        ("infix 5 ◌⊞◌\npub ◌⊞◌ : ℕ → ℕ → ℕ\na ⊞ _ = a", "1 ⊞ 2"),
    ] {
        let error = check_beside(specs, text).unwrap_err();
        assert_eq!(error.location_id(), CLAIM, "{error:?}");
    }

    // A constructor in scope would stop this pattern from binding a variable.
    let constructor = "pub from Prim.Native.Nat use zero as n\npub seven : ℕ\nseven = 7";
    check_beside(
        constructor,
        "elim specs.seven [ specs.ℕ.suc n ↦ n | _ ↦ 0 ]",
    )
    .unwrap();
}

#[test]
fn rejects_a_pattern_that_lacks_its_module() {
    let specs = "
pub data Side : Type 0 where
  up : Side
  flip : Side → Side

pattern abbrev pub upright : Side
upright = up";
    let matching = |name: &str| format!("elim specs.up [ specs.flip {name} ↦ 1 | _ ↦ 2 ]");

    for name in ["up", "upright"] {
        check_beside(specs, &matching(&format!("specs.{name}"))).unwrap();

        // The second check finds the module in the cache.
        for _ in 0..2 {
            let error = check_beside(specs, &matching(name)).unwrap_err();
            assert!(error.message().contains("binds a variable"), "{error:?}");
        }
    }
}

#[test]
fn rejects_a_macros_variable_in_a_pattern() {
    let specs = "pub data Two : Type 0 where\n  both : Unit {0} → Unit {0} → Two";
    let matching = |names: &str| {
        let text = format!("let $it = tt in elim (specs.both $it tt) [ specs.both {names} ↦ 1 ]");
        check_beside(specs, &text)
    };

    matching("a b").unwrap();
    for names in ["$it _", "$it «|»"] {
        let error = matching(names).unwrap_err();
        assert!(error.message().contains("match anything"), "{error:?}");
    }
}

#[test]
fn rejects_a_value_that_a_pattern_would_bind() {
    let specs = "pub LIMIT : ℕ\nLIMIT = 2\n
pub data Few : Type 0 where\n  none : Few\n  some : ℕ → Few\n  both : Few → Few → Few\n
pub few : Few\nfew = both none (some 7)";
    let matching = |pattern: &str| {
        let text = format!("elim specs.few [ specs.none ↦ 0 | {pattern} ↦ 1 | _ ↦ 2 ]");
        check_beside(specs, &text)
    };

    let names = ["n", "_", "N", "Limit", "limit_2", "n1", "_LIMIT", "0<n", "1≤n", "2n", "3rd", "n'"];
    for name in names {
        matching(&format!("specs.some {name}")).unwrap();
        matching(&format!("specs.both _ (specs.some {name})")).unwrap();
    }
    let constants = ["LIMIT", "«LIMIT»", "MAX_2", "-LIMIT", "u8::MAX", "types::LIMIT", "Color::Red"];
    let literals = ["1u8", "-1", "-1i8", "2f64", "1e5", "'a'"];
    for name in constants.into_iter().chain(literals) {
        for pattern in [
            format!("specs.some {name}"),
            format!("specs.both _ (specs.some {name})"),
        ] {
            let error = matching(&pattern).unwrap_err();
            assert!(error.message().contains("match anything"), "{error:?}");
        }
    }

    // Outside a pattern they are what they seem, or antt refuses them.
    check_beside(specs, "elim specs.few [ specs.some n ↦ specs.LIMIT | _ ↦ 1 ]").unwrap();
    let error = matching("specs.some 7").unwrap_err();
    assert!(!error.message().contains("match anything"), "{error:?}");
}

fn check_cases(is_open: bool, imported: &str, cases: &str) -> Result<Vec<u8>, Error> {
    let text = format!("λ code. elim code [ {cases} ]");
    check_size(is_open, imported, Term::snippet(&text, 0, CLAIM, ""))
}

/// Checks a function from a `Code` to a number, with the module of its type opened, or with some items imported.
fn check_size(is_open: bool, imported: &str, body: Term) -> Result<Vec<u8>, Error> {
    let specs = path(&["Host", "specs"]);
    let text = "pub from Prim.Native.Nat use ℕ\n
pub LIMIT : ℕ\nLIMIT = 2\n
pub record Pair : Type 0 where\n  pub EAX : ℕ\n  pub EBX : ℕ\n
infixr 20 ◌AND◌\npub data Code : Type 0 where\n  ADD MOV Op::SUB : Code\n  ◌AND◌ : Code → Code → Code\n  HAS : Pair → Code\n  NUM : ℕ → Code\n
pattern abbrev pub FIRST : Code\nFIRST = ADD\n";
    let mut files = Files::default();
    files.add("Lib.antt", text, NO_LOCATION);

    let mut module = Module::default();
    if is_open {
        module.open(specs.clone());
    } else {
        module.use_module(specs.clone());
    }
    let global = |name| Term::global(specs.clone(), name);
    let ty = Term::pi("code", global("Code"), global("ℕ"));
    module.define("size", ty, body, false, NO_LOCATION);
    if !imported.is_empty() {
        let line = format!("from Host.specs use {imported}");
        module.import_line(CLAIM, &line, "", NO_LOCATION);
    }

    let mut project = Project::default();
    project.add_files(&specs, files);
    project.add_module(&path(&["Host", "claims"]), module);
    check(project, "claims")
}

#[test]
fn accepts_what_a_pattern_matches_in_capitals() {
    check_cases(false, "", "specs.ADD ↦ 1 | _ ↦ 2").unwrap();
    check_cases(false, "ADD, MOV", "ADD ↦ 1 | MOV ↦ 2 | _ ↦ 3").unwrap();
    check_cases(false, "", "specs.Op::SUB ↦ 1 | _ ↦ 2").unwrap();
    check_cases(false, "FIRST", "FIRST ↦ 1 | _ ↦ 2").unwrap();
    check_cases(false, "◌AND◌", "a AND b ↦ 1 | _ ↦ 2").unwrap();
    check_cases(true, "", "ADD ↦ 1 | MOV ↦ 2 | _ ↦ 3").unwrap();
    check_cases(true, "", "Op::SUB ↦ 1 | _ ↦ 2").unwrap();
    check_cases(true, "", "FIRST ↦ 1 | _ ↦ 2").unwrap();
    check_cases(true, "", "(a AND b) AND _ ↦ 1 | _ ↦ 2").unwrap();

    // A field's name binds nothing.
    let cases = "specs.HAS (record { EAX = a ; EBX = b }) ↦ a | _ ↦ 2";
    check_cases(false, "", cases).unwrap();
}

#[test]
fn accepts_a_generated_pattern_in_capitals() {
    let mut cases = Fields::default();
    let text = "elim specs.ADD [ specs.ADD ↦ LEN | _ ↦ 1 ]";
    cases.push("ADD", Term::Number(0));
    cases.push("MOV", Term::Number(1));
    cases.push("Op::SUB", Term::Number(1));
    cases.push("◌AND◌", Term::lambda("ONE", Term::lambda("TWO", Term::Number(2))));
    cases.push("HAS", Term::lambda("PAIR", Term::Number(3)));
    cases.push("NUM", Term::lambda("LEN", Term::snippet(text, 0, CLAIM, "")));

    let body = Term::cases(path(&["Host", "specs"]), cases);
    check_size(false, "", body).unwrap();
}

#[test]
fn rejects_a_value_in_a_pattern_though_it_is_in_scope() {
    for body in ["1", "LIMIT"] {
        let cases = format!("specs.NUM LIMIT ↦ {body} | _ ↦ 3");
        let error = check_cases(false, "LIMIT", &cases).unwrap_err();
        assert!(error.message().contains("match anything"), "{error:?}");
        assert_eq!(error.location_id(), CLAIM);
    }

    // It would match `MOV` and all others.
    let error = check_cases(false, "", "specs.ADD ↦ 1 | MOV ↦ 2").unwrap_err();
    assert!(error.message().contains("write a variant's path"), "{error:?}");
}

#[test]
fn rejects_such_a_pattern_in_text_that_never_names_the_module() {
    let mut text = "pub data Side : Type 0 where\n  up : Side\n  flip : Side → Side\n".to_string();
    text += "pattern abbrev pub upright : Side\nupright = up\n";
    text.extend((0..1000).map(|it| format!("pub item{it} : Type 1\nitem{it} = Type 0\n")));

    let (specs, mut files) = (path(&["Host", "specs"]), Files::default());
    files.add("Lib.antt", &text, NO_LOCATION);
    let (names, mut opened) = (path(&["Host", "names"]), Files::default());
    opened.add("Lib.antt", "pub from Host.specs use flip", NO_LOCATION);

    let snippet = |text| Term::snippet(text, 0, CLAIM, "");
    let side = Term::global(specs.clone(), "Side");
    let ty = Term::pi("side", side, snippet("Type 1"));
    let body = snippet("elim side [ flip upright ↦ Type 0 | _ ↦ Type 0 ]");
    let mut module = Module::default();
    module.open(names.clone());
    module.use_module(specs.clone());
    module.define("claim", ty, Term::lambda("side", body), false, CLAIM);

    let mut project = Project::default();
    project.add_files(&specs, files);
    project.add_files(&names, opened);
    project.add_module(&path(&["Host", "claims"]), module);
    let error = check(project, "claims").unwrap_err();
    assert!(error.message().contains("binds a variable"), "{error:?}");
}

/// Checks a file beside a generated type, which has a constructor of two fields and one of none.
/// Another generated module uses the library `specs`.
fn check_passing_on(library: &str, line: &str) -> Result<Vec<u8>, Error> {
    let types = path(&["Host", "types"]);
    let shape = || Term::global(types.clone(), "Shape");
    let mut constructors = Fields::default();
    constructors.push("dot", shape());
    constructors.push("both", Term::pi("a", shape(), Term::pi("b", shape(), shape())));

    let mut module = Module::default();
    let ty = Term::snippet("Type 0", 0, NO_LOCATION, "");
    module.define("Shape", ty, Term::Data(constructors), false, NO_LOCATION);

    let mut files = Files::default();
    files.add("Lib.antt", "pub mod Inner", NO_LOCATION);
    files.add("Inner.antt", line, PROOF_FILE);

    let mut project = Project::default();
    project.add_module(&types, module);
    project.add_files(&path(&["Host", library]), files);
    if library == "specs" {
        let mut user = Module::default();
        user.use_module(path(&["Host", library]));
        project.add_module(&path(&["Host", "contracts"]), user);
    }
    check(project, "passing")
}

#[test]
fn rejects_a_constructor_that_is_passed_on_under_another_name() {
    for line in [
        "pub from Host.types use both, dot as point",
        "from Host.types use both as pair",
    ] {
        check_passing_on("specs", line).unwrap();
    }
    check_passing_on("proofs", "pub from Host.types use both as pair").unwrap();

    for line in [
        "pub from Host.types use both as pair",
        "pub from Host.types use «both» as pair",
        "pub from Host.types.Shape use both as pair",
    ] {
        let error = check_passing_on("specs", line).unwrap_err();
        assert!(error.message().contains("declared name"), "{error:?}");
        assert_eq!(error.location_id(), PROOF_FILE, "{error:?}");
    }
}

#[test]
fn rejects_a_module_that_is_written_in_place() {
    check_passing_on("specs", "mod Inner where\nfrom Host.types use dot").unwrap();
    check_passing_on("specs", "mod _ (it : Type 0) where\n  own : Type 0\n  own = it").unwrap();

    for library in ["specs", "proofs"] {
        for lines in [
            "pub mod Below where\n  pub from Host.types use both as pair",
            "mod Below where pub from Host.types use both as pair",
            "pub mod Below (it : do Type 0) where\n  pub from Host.types use both as pair",
            "mod Below (it : Type 0) where\n  own : Type 0\n  own = it",
            "pub   mod   Below\n\n  where\n    pub from Host.types use both as pair",
            "mod Below\n-- why\n  where\n    pub from Host.types use both as pair",
            "mod -- why\n  Below where\n    pub from Host.types use both as pair",
            "-- The model's module.\nmod Below -- why\n  where\n    from Host.types use dot",
        ] {
            let error = check_passing_on(library, lines).unwrap_err();
            assert!(error.message().contains("a file of its own"), "{error:?}");
            assert_eq!(error.location_id(), PROOF_FILE, "{error:?}");
        }
    }
}

#[test]
fn rejects_a_module_that_hides_a_library() {
    let mut files = Files::default();
    files.add("Lib.antt", "pub mod Host", NO_LOCATION);
    files.add("Host.antt", "", PROOF_FILE);

    let mut project = Project::default();
    project.add_files(&path(&["Host", "specs"]), files);
    let error = check(project, "hiding").unwrap_err();
    assert!(error.message().contains("begins a library's path"), "{error:?}");
    assert_eq!(error.location_id(), PROOF_FILE, "{error:?}");
}

#[test]
fn rejects_such_a_pattern_at_a_type_that_is_slow_to_compute() {
    let specs = "
from Prim.Native.Nat use suc, zero, ℕ

pub data Side : Type 0 where
  up : Side
  down : Side

abbrev pub Slow : ℕ → Type 0
Slow zero = Side
Slow (suc n) = Slow n

pub data Holder : Type 0 where
  empty : Holder
  holding : Slow 20000 → Holder";
    let binding = |name: &str| format!("elim specs.empty [ specs.holding {name} ↦ 1 | _ ↦ 2 ]");

    let error = check_beside(specs, &binding("up")).map(drop).unwrap_err();
    assert!(error.message().contains("binds a variable"), "{error:?}");
    check_beside(specs, &binding("_")).unwrap();
}

#[test]
fn rejects_two_files_for_one_module() {
    let mut files = Files::default();
    files.add("A.antt", "", 0);
    files.add("A/Lib.antt", "", 1);

    let mut project = Project::default();
    project.add_files(&path(&["First"]), files);

    let error = check(project, "first").unwrap_err();
    assert_eq!(error.message(), "two files define `First.A`");
}

#[test]
fn rejects_a_damaged_interface() {
    let [claims, others] = ["n ≤ n + 1", "n ≤ n + 2"].map(|it| state(it).unwrap());
    let [theorem, other] = [&claims, &others].map(|it| prove("First", it, BY_OMEGA).unwrap());
    let without_records = |bytes: Vec<u8>| bytes[antt_facade::records_length(&bytes)..].to_vec();
    let [theorem, other] = [theorem, other].map(without_records);
    let length = theorem.len();
    let floors_end = theorem.iter().position(|&byte| byte == 0).unwrap();

    // Each replaces some of the theorem's bytes, at either end, in the floors, or in antt's parts.
    for (range, bytes) in [
        (0..1, &[theorem[0] ^ 1][..]),
        (floors_end..floors_end, b"1 0 claim Host claims\n"),
        (length / 2..length / 2 + 1, &[theorem[length / 2] ^ 1]),
        (floors_end..length - 32, &other[floors_end..length - 32]),
        (length - 32..length, &other[length - 32..]),
        (length - 1..length, &[]),
    ] {
        let mut damaged = theorem.clone();
        damaged.splice(range, bytes.iter().copied());

        let error = restate(&claims, &damaged).unwrap_err();
        assert_eq!(error.message(), "an interface is damaged");
    }
}

#[test]
fn lists_a_files_public_functions() {
    let names = antt_facade::public_functions(
        "mod M {𝓁} where
-- pub commented : Unit
abbrev pub first : Unit
first = tt

private : Unit
private = tt

mod _ (x : Unit) where
  pub f-label : Unit
  f-label = x
",
    );

    let found = Vec::from_iter((0..names.count()).map(|index| names.get(index)));
    assert_eq!(found, ["first", "f-label"]);
}

#[test]
fn lists_the_fields_that_a_function_gives() {
    let names = antt_facade::given_fields(
        "abbrev pub f : (g : _) → f-given g
f g = let it = tt in record {
  loop-i = λ _. record { inner = it };
  -- loop-i-measure = λ _. 0;
  loop-j = it;
}
",
    );

    let found = Vec::from_iter((0..names.count()).map(|index| names.get(index)));
    assert_eq!(found, ["f.loop-i", "f.loop-j"]);
}

#[test]
fn lists_the_paths_that_a_file_names() {
    let names = antt_facade::named_paths(
        "mod M {𝓁} where
-- use a.Commented
use a.Whole as Renamed
from a.«in» {𝓁} use x
from package.a use First.x, Second.y

first : Unit
first = package.a.Third.z
",
    );

    let mut found = Vec::from_iter((0..names.count()).map(|index| names.get(index)));
    found.sort();
    let expected = ["a.First", "a.Second", "a.Third.z", "a.Whole", "a.in"];
    assert_eq!(found, expected);
}

#[test]
fn splits_a_product_under_a_lambda() {
    let text = "λ run. (total (a × b) run)\n    -- c × d\n    × (e × f)";
    let product = antt_facade::Product::new(text);

    let factor = |index| {
        (
            product.head(index),
            &text[product.start(index)..product.end(index)],
        )
    };
    let factors = Vec::from_iter((0..product.count()).map(factor));
    assert_eq!(factors, [("total", "(total (a × b) run)"), ("", "(e × f)")]);
    assert_eq!(product.variable(), "run");

    let with_more = antt_facade::Product::new("λ run. a where a = b");
    assert_eq!(with_more.count(), 0);
}

#[test]
fn finds_a_binder_out_of_place() {
    let is_misplaced = |text| antt_facade::binds_elsewhere(text, "x", 1);

    assert!(!is_misplaced("f (λ _ x y. x) λ (a x : ℕ). x -- λ x. x"));
    assert!(is_misplaced("f (λ _ x y. x) λ _ y x. x"));
    assert!(is_misplaced("λ «x». x"));
    assert!(is_misplaced("f\n× g λ (x : ℕ). x"));
}

fn strings(names: antt_facade::Names) -> Vec<String> {
    Vec::from_iter((0..names.count()).map(|index| names.get(index).trim().to_string()))
}

#[test]
fn lists_the_binders_of_one_lambda() {
    let binders = |text| strings(antt_facade::binders(text));

    assert_eq!(
        binders("(λ _ (x _ : ℕ) «data». λ y. x)"),
        ["_", "x", "_", "data"]
    );
    assert_eq!(binders("λ (a, b) {c}. a"), ["", ""]);
    assert!(binders("(λ x. x) y").is_empty());
}

#[test]
fn finds_the_item_that_a_list_brings() {
    let called_b = |list| strings(antt_facade::whole_paths(&format!("from M use {list}"), "b"));

    assert_eq!(called_b("c, -- first\n «a» as\n b"), ["M.a"]);
    assert_eq!(called_b("«b»"), ["M.b"]);
    assert!(called_b("a {- c, b, d -}, b as e").is_empty());
}

#[test]
fn lists_an_argument_at_each_use() {
    let second = |text| strings(antt_facade::arguments(text, "m.f", 1));

    assert_eq!(
        second("m.f a (g b) × m.«f» _ «c» -- m.f d e"),
        ["(g b)", "c"]
    );
    assert_eq!(second("elim x [ m.f a _ ↦ a ]"), ["_"]);
    assert_eq!(second("m.f a λ x. x"), ["λ x. x"]);
    assert_eq!(second("m.f {0} a b"), ["b"]);
    assert_eq!(second("(m.f a) b"), [""]);
    assert_eq!(second("outer.m.f a b × mm.f c d"), ["b"]);
}

#[test]
fn lists_each_name_that_ends_in_a_part() {
    let first = |text| strings(antt_facade::arguments(text, ".f", 0));

    assert_eq!(first("f a × m.«f» b × m.gf c"), ["f", "", "a", "m.f", "", "b"]);
    assert_eq!(first("λ f. a"), ["f", "", ""]);
    assert_eq!(first("(f a"), ["f", "", ""]);
}

#[test]
fn finds_each_name_that_starts_with_a_part() {
    let has = |text| !strings(antt_facade::arguments(text, "f.", 0)).is_empty();

    for text in ["g f", "f.0", "f-a", "«f».a", "g (f .a)", "λ f. a", "(g a"] {
        assert!(has(text), "{text}");
    }
    assert!(!has("m.f × fg.a × g-f -- f"));
}

#[test]
fn marks_a_use_that_ends_a_pattern() {
    let mark = |text| strings(antt_facade::arguments(text, ".f", 0)).swap_remove(1);

    assert_eq!(mark("elim x [ f a ↦ b ]"), "↦");
    assert_eq!(mark("elim x [ g ((f a)) ↦ b ]"), "↦");
    assert_eq!(mark("elim x [ (f a, c) ↦ b ]"), "↦");
    assert_eq!(mark("elim x [ ((f a)) c ↦ b ]"), "");
    assert_eq!(mark("elim x [ a ↦ f b ]"), "");
    assert_eq!(mark("elim (f x) [ a ↦ b ]"), "");
}

#[test]
fn an_interface_has_just_the_items_that_are_passed_on() {
    let interface = |other: &str| {
        let mut passing = Module::default();
        passing.pass_on(path(&["Bottom"]), "Kept");

        let mut project = Project::default();
        let text =
            format!("pub Kept : Type 0\nKept = Unit\n\npub {other} : Type 0\n{other} = Unit");
        let mut files = Files::default();
        files.add("Lib.antt", &text, NO_LOCATION);
        project.add_files(&path(&["Bottom"]), files);
        project.add_module(&path(&["Middle"]), passing);
        project.export(&path(&["Middle"]));
        check(project, &format!("passing-{other}")).unwrap()
    };
    assert_eq!(interface("Left"), interface("Renamed"));

    let cite = |item| {
        let mut top = Module::default();
        top.define(
            "It",
            Term::Universe(0),
            Term::global(path(&["Bottom"]), item),
            false,
            NO_LOCATION,
        );

        let mut project = Project::default();
        project.add_interface(&interface("Left"));
        project.redirect(path(&["Bottom"]), path(&["Middle"]));
        project.add_module(&path(&["Top"]), top);
        check(project, &format!("citing-{item}"))
    };
    cite("Kept").unwrap();
    cite("Left").unwrap_err();
}

#[test]
fn splits_a_product_at_any_indent() {
    for line_start in ["\n", "\n    "] {
        let text = "\nλ run. first run\n× second\n  run\n".replace('\n', line_start);
        let product = antt_facade::Product::new(&text);

        let factor = |index| &text[product.start(index)..product.end(index)];
        assert_eq!(product.count(), 2);
        assert_eq!(factor(0), "first run");
        assert_eq!(factor(1), format!("second{line_start}  run"));
    }
}

#[test]
fn checks_every_file_of_a_whole_folder() {
    let files = [
        ("Lib.antt", "pub mod Sub"),
        ("Sub/Lib.antt", "pub mod Leaf"),
        ("Sub/Leaf.antt", ""),
    ];

    // The last round has no hole.
    for broken in 0..=files.len() {
        let step = format!("whole-{broken}");
        let folder =
            std::env::temp_dir().join(format!("antt-facade-{}-{step}", std::process::id()));
        std::fs::create_dir_all(folder.join("Sub")).unwrap();

        for (index, (file, header)) in files.iter().enumerate() {
            let value = if index == broken { "?" } else { "tt" };
            std::fs::write(
                folder.join(file),
                format!("{header}\nit : Unit {{0}}\nit = {value}\n"),
            )
            .unwrap();
        }

        let mut project = Project::default();
        project.add_folder("Whole", folder.to_str().unwrap());
        project.check_whole("Whole");

        let outcome = check(project, &step);
        assert_eq!(
            outcome.is_ok(),
            broken == files.len(),
            "{broken}: {outcome:?}"
        );
    }
}

#[test]
fn refuses_a_library_that_is_given_twice() {
    let project = |below: &[u8]| {
        let (mut project, mut files) = (Project::default(), Files::default());
        if !below.is_empty() {
            project.add_interface(below);
        }
        files.add("Lib.antt", "pub it : Unit {0}\nit = tt\n", NO_LOCATION);
        project.add_files(&path(&["Twice"]), files);
        project.export(&path(&["Twice"]));
        project
    };
    let interface = check(project(&[]), "once").unwrap();
    let error = check(project(&interface), "twice").unwrap_err();
    assert!(error.message().contains("and given by an interface"), "{error:?}");
}

/// A module with a snippet, in which `v` is a record, below one that cites it and defines a number.
fn below_a_number(text: &str, number: u128) -> Project {
    let specs = "
pub from Prim.Native.Nat use ℕ

pub data Side : Type 0 where
  up : Side
  flip : Side → Side

pub record R : Type 0 where
  pub x : ℕ

pub r : R
r = record { x = 1 }
";
    let mut files = Files::default();
    files.add("Lib.antt", specs, NO_LOCATION);
    let library = path(&["Example", "specs"]);
    let cite = |item| Term::global(library.clone(), item);

    let (mut lower, mut upper) = (Module::default(), Module::default());
    lower.use_module(library.clone());
    let body = Term::let_in("v", cite("r"), Term::snippet(text, 4, CLAIM, ""));
    lower.define("it", cite("ℕ"), body, false, NO_LOCATION);
    let same = Term::global(path(&["Low"]), "it");
    upper.define("same", cite("ℕ"), same, false, NO_LOCATION);
    upper.define("other", cite("ℕ"), Term::Number(number), false, NO_LOCATION);

    let mut project = Project::default();
    project.add_files(&library, files);
    project.add_module(&path(&["Low"]), lower);
    project.add_module(&path(&["High"]), upper);
    project
}

#[test]
fn a_kept_cache_repeats_a_refusal_below_an_edit() {
    let text = "elim specs.up [ specs.flip up ↦ 1 | _ ↦ 2 ]";
    let first = check(below_a_number(text, 0), "below").unwrap_err();
    assert!(first.message().contains("binds a variable"), "{first:?}");
    for number in [0, 1, 1, 2] {
        assert_eq!(check(below_a_number(text, number), "below").unwrap_err(), first);
    }
}

#[test]
fn a_kept_cache_sees_each_edit_of_a_snippet() {
    for text in ["?", "v", "v.y", "Type 0"] {
        check(below_a_number("v.x", 0), "edits").unwrap();
        check(below_a_number(text, 0), "edits").unwrap_err();
        check(below_a_number(text, 1), "edits").unwrap_err();
    }
}

#[test]
fn refuses_a_cache_that_saw_a_fault() {
    let cache = std::env::temp_dir().join(format!("antt-facade-fault-{}", std::process::id()));
    let is_accepted = || {
        let mut project = Project::default();
        project.add_module(&path(&["Own"]), Module::default());
        antt_facade::check(project, cache.to_str().unwrap(), 1).is_accepted()
    };

    assert!(is_accepted());
    std::fs::write(cache.join("fault"), []).unwrap();
    assert!(!is_accepted());
}

#[test]
fn rejects_a_value_in_destructuring_patterns() {
    let specs = "
pub record Pair : Type 0 where
  pub EAX : ℕ
  pub EBX : ℕ

pub pair : ℕ × ℕ
pair = (8, 9)

pub rec : Pair
rec = record { EAX = 8 ; EBX = 9 }
";
    for valid in [
        "let (a, _) = specs.pair in a",
        "let (limit_2, _) = specs.pair in limit_2",
        "let (0<n, _) = specs.pair in 0<n",
        "let f : specs.ℕ × specs.ℕ → specs.ℕ = λ (a, _). a in f specs.pair",
        "let record { EAX = a ; EBX = _ } = specs.rec in a",
    ] {
        check_beside(specs, valid).unwrap();
    }

    let bad_names = [
        "LIMIT",
        "1u8",
        "1f64",
        "'a'",
        "u8::MAX",
        "Color::Red",
        "-0xFF",
        "+0xFF",
        "-0b1010",
        "-0o77",
        "+1",
        "-1",
        "-limit",
        "&LIMIT",
        "*limit",
        "n+1",
        "x∷[]",
    ];
    for name in bad_names {
        for text in [
            format!("let ({name}, _) = specs.pair in {name}"),
            format!("let f : specs.ℕ × specs.ℕ → specs.ℕ = λ ({name}, _). {name} in f specs.pair"),
            format!("let record {{ EAX = {name} ; EBX = _ }} = specs.rec in {name}"),
        ] {
            let error = check_beside(specs, &text).unwrap_err();
            assert!(
                error.message().contains("match anything"),
                "{text}: {error:?}"
            );
            assert_eq!(error.location_id(), CLAIM, "{text}: {error:?}");
        }
    }
}

#[test]
fn rejects_a_value_in_a_specs_file() {
    let check_spec = |body: &str, step: &str| {
        let mut files = Files::default();
        let text = format!(
            "pub from Prim.Native.Nat use ℕ\n\
             pub data Option (A : Type 0) : Type 0 where\n  none : Option A\n  some : A → Option A\n\
             pub data Op : Type 0 where\n  ADD : Op\n  MOV : Op\n\
             {body}\n"
        );
        files.add("Lib.antt", &text, PROOF_FILE);
        let mut project = Project::default();
        project.add_files(&path(&["Host", "specs"]), files);
        check(project, step)
    };

    // Real uppercase constructors and ordinary pattern variables remain accepted.
    check_spec(
        "abbrev pub ok_op : Op → ℕ\nok_op x = elim x [ ADD ↦ 1 | MOV ↦ 2 ]\n\
         abbrev pub ok_var : Option ℕ → ℕ\nok_var x = elim x [ some n ↦ n | none ↦ 0 ]",
        "spec-ok",
    )
    .unwrap();

    for (idx, bad) in [
        "abbrev pub f : Option ℕ → ℕ\nf x = elim x [ some LIMIT ↦ 1 | _ ↦ 2 ]",
        "abbrev pub f : Option ℕ → ℕ\nf x = elim x [ some 5u8 ↦ 1 | _ ↦ 2 ]",
        "abbrev pub f : Option ℕ → ℕ\nf x = elim x [ some u8::MAX ↦ 1 | _ ↦ 2 ]",
        "abbrev pub f : ℕ × ℕ → ℕ\nf p = let (LIMIT, _) = p in LIMIT",
        "abbrev pub f : Option ℕ → ℕ\nf (some LIMIT) = 1\nf none = 0",
    ]
    .into_iter()
    .enumerate()
    {
        let step = format!("spec-bad-{idx}");
        // Both initial and cached runs refuse it.
        for _ in 0..2 {
            let error = check_spec(bad, &step).unwrap_err();
            assert!(
                error.message().contains("match anything"),
                "{bad}: {error:?}"
            );
            assert_eq!(error.location_id(), PROOF_FILE, "{bad}: {error:?}");
        }
    }
}

#[test]
fn rejects_misspelled_constructors_on_option_result_and_field_only_enums() {
    let specs = "
pub data Option (A : Type 0) : Type 0 where
  none : Option A
  some : A → Option A

pub data Result (T E : Type 0) : Type 0 where
  Ok : T → Result T E
  Err : E → Result T E

pub data Wrap : Type 0 where
  A : ℕ → Wrap
  B : ℕ → Wrap

pub nested_opt : Option (Option ℕ)
nested_opt = some none

pub nested_res : Result (Result ℕ ℕ) ℕ
nested_res = Ok (Err 7)

pub wrap : Wrap
wrap = B 7
";
    for bad in [
        "elim specs.nested_opt [ specs.some (specs.some _) ↦ 0 | Non ↦ 1 ]",
        "elim specs.nested_opt [ specs.some (specs.some _) ↦ 0 | Nothing ↦ 1 ]",
        "elim specs.nested_res [ specs.Ok (specs.Ok _) ↦ 0 | Eror ↦ 1 ]",
        "elim specs.wrap [ specs.A _ ↦ 0 | Baa ↦ 1 ]",
    ] {
        let error = check_beside(specs, bad).unwrap_err();
        assert!(
            error.message().contains("binds a variable"),
            "{bad}: {error:?}"
        );
        assert_eq!(error.location_id(), CLAIM, "{bad}: {error:?}");
    }

    for ok in [
        "elim specs.nested_opt [ specs.some (specs.some _) ↦ 0 | other ↦ 1 ]",
        "elim specs.nested_opt [ specs.some (specs.some _) ↦ 0 | N ↦ 1 ]",
        "elim specs.nested_res [ specs.Ok (specs.Ok _) ↦ 0 | err ↦ 1 ]",
        "elim specs.wrap [ specs.A _ ↦ 0 | other ↦ 1 ]",
    ] {
        check_beside(specs, ok).unwrap();
    }
}

#[test]
fn rejects_an_own_crate_scalar_constant_in_a_pattern() {
    let specs_path = path(&["Rattle", "app", "specs"]);
    let types_path = path(&["Rattle", "app", "types"]);
    let other_types_path = path(&["Rattle", "other", "types"]);

    let specs_text = "pub from Prim.Native.Nat use ℕ\n\
         pub data Bool : Type 0 where\n  false : Bool\n  true : Bool\n\
         pub data ℤ : Type 0 where\n  pos : ℕ → ℤ\n\
         pub data List (A : Type 0) : Type 0 where\n  nil : List A\n\
         pub data Few : Type 0 where\n  none : Few\n  some : ℕ → Few\n\
         pub few : Few\nfew = some 7\n";

    let build_types = |include_constants: bool| {
        let mut types_mod = Module::default();
        let mut empty_sig = antt_facade::Signature::above(antt_facade::Level::number(0));
        empty_sig.leave_out_level();
        empty_sig.leave_out_instance();
        types_mod.set_signature(empty_sig);
        let nat = Term::global(specs_path.clone(), "ℕ");
        let bool_ty = Term::global(specs_path.clone(), "Bool");
        let int_ty = Term::global(specs_path.clone(), "ℤ");
        let list_nat_ty = Term::apply(
            Term::global(specs_path.clone(), "List"),
            nat.clone(),
        );
        if include_constants {
            types_mod.define("N", nat.clone(), Term::Number(5), false, CLAIM);
            types_mod.define("limit", nat.clone(), Term::Number(5), false, CLAIM);
            types_mod.define(
                "flag",
                bool_ty,
                Term::global(specs_path.clone(), "true"),
                false,
                CLAIM,
            );
            types_mod.define(
                "neg",
                int_ty,
                Term::apply(Term::global(specs_path.clone(), "pos"), Term::Number(1)),
                false,
                CLAIM,
            );
            types_mod.define(
                "arr",
                list_nat_ty,
                Term::global(specs_path.clone(), "nil"),
                false,
                CLAIM,
            );
        }
        // A type alias (`Type 0`), `-id`, and `-stage` metadata in `types` are NOT scalar constants.
        types_mod.define("Alias", Term::Universe(0), nat.clone(), false, CLAIM);
        types_mod.define("stat-id", nat.clone(), Term::Number(1), false, CLAIM);
        types_mod.define("ty-stage", nat, Term::Number(1), false, CLAIM);
        types_mod
    };

    let run_case = |target: &[&str], pat: &str, include_constants: bool, layered: bool, step: &str| {
        let mut files = Files::default();
        files.add("Lib.antt", specs_text, NO_LOCATION);

        let nat = Term::global(specs_path.clone(), "ℕ");
        let mut other_types_mod = Module::default();
        let mut empty_sig = antt_facade::Signature::above(antt_facade::Level::number(0));
        empty_sig.leave_out_level();
        empty_sig.leave_out_instance();
        other_types_mod.set_signature(empty_sig);
        other_types_mod.define("foreign", nat.clone(), Term::Number(9), false, CLAIM);

        let mut contracts_mod = Module::default();
        contracts_mod.use_module(specs_path.clone());
        if layered {
            // 512+ definitions on an exported library trigger `in_layers` -> `Library::beside`.
            for i in 0..520 {
                contracts_mod.define(
                    &format!("filler_{i}"),
                    nat.clone(),
                    Term::Number(i),
                    false,
                    NO_LOCATION,
                );
            }
        }
        let text = format!("elim specs.few [ specs.some {pat} ↦ 1 | _ ↦ 2 ]");
        contracts_mod.define("claim", nat, Term::snippet(&text, 0, CLAIM, ""), false, CLAIM);

        let target_path = path(target);
        let mut project = Project::default();
        project.add_files(&specs_path, files);
        project.add_module(&types_path, build_types(include_constants));
        project.add_module(&other_types_path, other_types_mod);
        project.add_module(&target_path, contracts_mod);
        if layered {
            project.export(&target_path);
        }
        check(project, step)
    };

    // Allowed: ordinary vars, type aliases, `-id`/`-stage` metadata, and other crates' constants.
    for ok in ["other", "Alias", "stat-id", "ty-stage", "foreign"] {
        run_case(&["Rattle", "app", "contracts"], ok, true, false, &format!("const-ok-{ok}"))
            .unwrap();
    }

    // Refused across `ℕ`, `Bool`, `ℤ`, and `List ℕ` scalar/array constants in `contracts`,
    // and in a program's one-step `crate.contracts` and `crate.closures`.
    for bad in ["N", "limit", "flag", "neg", "arr"] {
        let error = run_case(
            &["Rattle", "app", "contracts"],
            bad,
            true,
            false,
            &format!("const-bad-{bad}"),
        )
        .unwrap_err();
        assert!(
            error.message().contains("match anything"),
            "{bad}: {error:?}"
        );
        assert_eq!(error.location_id(), CLAIM, "{bad}: {error:?}");
    }
    for target in [
        &["Rattle", "app", "crate", "contracts"][..],
        &["Rattle", "app", "crate", "closures"][..],
    ] {
        let error = run_case(
            target,
            "limit",
            true,
            false,
            &format!("const-priv-{}", target[3]),
        )
        .unwrap_err();
        assert!(
            error.message().contains("match anything"),
            "{target:?}: {error:?}"
        );
        assert_eq!(error.location_id(), CLAIM, "{target:?}: {error:?}");
    }

    // A layered (sliced via `Library::beside`) library retains its crate's constants.
    let layered_err = run_case(
        &["Rattle", "app", "contracts"],
        "limit",
        true,
        true,
        "const-layered",
    )
    .unwrap_err();
    assert!(
        layered_err.message().contains("match anything"),
        "layered: {layered_err:?}"
    );
    assert_eq!(layered_err.location_id(), CLAIM, "layered: {layered_err:?}");

    // Cache soundness: reusing the same cache after adding `limit` to `types` must invalidate
    // the cached acceptance of `Rattle.app.contracts` (requires `constants` in `sum_of_roots`).
    run_case(
        &["Rattle", "app", "contracts"],
        "limit",
        false,
        false,
        "const-cache-invalidation",
    )
    .unwrap();
    let cache_err = run_case(
        &["Rattle", "app", "contracts"],
        "limit",
        true,
        false,
        "const-cache-invalidation",
    )
    .unwrap_err();
    assert!(
        cache_err.message().contains("match anything"),
        "cache invalidation: {cache_err:?}"
    );
    assert_eq!(cache_err.location_id(), CLAIM, "cache invalidation: {cache_err:?}");
}
