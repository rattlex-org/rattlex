// Copyright 2026 Open Rattle contributors
// SPDX-License-Identifier: Apache-2.0
// Modified by RattleX Contributors (2026): extend pattern checks to destructuring, specs/, literals, and crate constants

//! Refuses a pattern that seems to compare with a constant or a literal, but binds a variable.

use antt_elab::plugin::Refusal;
use antt_elab::report::LIKE_A_CONSTRUCTOR_NOTE;
use antt_elab::session::entry::BoundBy;
use antt_elab::session::entry::Built;
use antt_elab::session::entry::PatternVariable;
use antt_elab::span::Span;

use super::Replay;

const INT_SUFFIXES: [&str; 12] = [
    "u8", "u16", "u32", "u64", "u128", "usize", "i8", "i16", "i32", "i64", "i128", "isize",
];

const FLOAT_SUFFIXES: [&str; 2] = ["f32", "f64"];

fn is_checked_pattern(by: BoundBy) -> bool {
    matches!(by, BoundBy::Match | BoundBy::Let | BoundBy::Lambda)
}

fn value_pattern_message(name: &str) -> String {
    format!(
        "`{name}` would match anything in a pattern; compare with it by `≡`, write a variant's path, \
         or rename a variable"
    )
}

/// Checks a pattern variable in a source `.antt` file (such as `specs/`).
/// Returns a warning note recognized by [`antt_elab::report::is_a_warning`] so own modules refuse it.
pub(crate) fn check_file_pattern(var: &PatternVariable) -> Option<String> {
    if is_checked_pattern(var.by) && reads_as_a_value(&var.name) {
        Some(format!(
            "{LIKE_A_CONSTRUCTOR_NOTE}{}",
            value_pattern_message(&var.name)
        ))
    } else {
        None
    }
}

impl<'t> Replay<'_, '_, '_, 't> {
    /// `texts` is where the authors' text lies. antt gives no warning, since it doesn't know the code's
    /// constants and literals.
    pub(super) fn check_matches(&self, built: &Built<'t>, texts: &[Span]) -> Result<(), Refusal> {
        if texts.is_empty() {
            return Ok(());
        }

        // The compiler's own patterns lie in none.
        let is_written = |at: Span| texts.iter().any(|it| it.covers(at));
        let mut variables = built.pattern_variables(&self.names).into_iter();
        let value = variables.find(|it| {
            is_checked_pattern(it.by)
                && (reads_as_a_value(&it.name) || self.constants.contains(&it.name))
                && is_written(it.at)
        });
        value.map_or(Ok(()), |PatternVariable { at, name, .. }| {
            Err(Refusal::new(at, value_pattern_message(&name)))
        })
    }
}

/// Like `LIMIT`, `-1`, `+1`, `1u8`, `0xFF`, `'a'`, `u8::MAX`, `-limit`, `&LIMIT`, `n+1`, `x∷[]`. antt takes each for one name.
pub(crate) fn reads_as_a_value(name: &str) -> bool {
    let positive = name.strip_prefix(['-', '+']).unwrap_or(name);
    let is_quoted = name.len() > 2 && name.starts_with('\'') && name.ends_with('\'');
    is_in_capitals(positive)
        || is_a_number(positive)
        || is_quoted
        || name.contains("::")
        || is_signed_or_joined_op(name)
}

/// A single capital is as likely a variable (unless declared as a crate constant).
fn is_in_capitals(name: &str) -> bool {
    let is_in_one = |it: char| it.is_ascii_uppercase() || it.is_ascii_digit() || it == '_';
    let begins_one = name.starts_with(|it: char| it.is_ascii_uppercase());
    name.len() > 1 && begins_one && name.chars().all(is_in_one)
}

/// `0<n` and `2n` are good names for variables.
fn is_a_number(name: &str) -> bool {
    let (digits, is_float_suffix) = match FLOAT_SUFFIXES.iter().find_map(|it| name.strip_suffix(it)) {
        Some(rest) => (rest, true),
        None => (
            INT_SUFFIXES
                .iter()
                .find_map(|it| name.strip_suffix(it))
                .unwrap_or(name),
            false,
        ),
    };
    if !is_float_suffix
        && let Some(rest) = digits.strip_prefix("0x").or_else(|| digits.strip_prefix("0X"))
    {
        return rest.chars().any(|c| c.is_ascii_hexdigit())
            && rest.chars().all(|c| c.is_ascii_hexdigit() || c == '_');
    }
    if !is_float_suffix
        && let Some(rest) = digits.strip_prefix("0b").or_else(|| digits.strip_prefix("0B"))
    {
        return rest.chars().any(|c| matches!(c, '0' | '1'))
            && rest.chars().all(|c| matches!(c, '0' | '1' | '_'));
    }
    if !is_float_suffix
        && let Some(rest) = digits.strip_prefix("0o").or_else(|| digits.strip_prefix("0O"))
    {
        return rest.chars().any(|c| matches!(c, '0'..='7'))
            && rest.chars().all(|c| matches!(c, '0'..='7' | '_'));
    }
    let begins_one = digits.starts_with(|it: char| it.is_ascii_digit());
    begins_one && digits.replace('_', "").parse::<f64>().is_ok()
}

/// Catches unspaced operator patterns like `-limit`, `+limit`, `&LIMIT`, `*limit`, `n+1`, `x∷[]`,
/// while keeping legitimate hypothesis and identifier names like `0<n`, `1≤n`, `a-b`, `n'`, `_LIMIT`.
fn is_signed_or_joined_op(name: &str) -> bool {
    if name.starts_with('◌') || name.ends_with('◌') {
        return false;
    }
    if let Some(rest) = name.strip_prefix(['-', '+'])
        && rest.starts_with(|c: char| c.is_ascii_alphanumeric())
    {
        return true;
    }
    if name.len() > 1 && name.starts_with(['&', '*', '!']) {
        return true;
    }
    name.contains(['+', '*', '/', '%', '&', '|', '^', '!', '∷'])
        && name.chars().any(|c| c.is_alphanumeric())
}

#[cfg(test)]
mod tests {
    use super::reads_as_a_value;

    #[test]
    fn value_like_names_are_recognized() {
        for bad in [
            "LIMIT",
            "MAX_LEN",
            "1u8",
            "0usize",
            "1.5f64",
            "-1",
            "+1",
            "-0xFF",
            "+0xFF",
            "0xFFu8",
            "0b1010u8",
            "0o77usize",
            "'a'",
            "u8::MAX",
            "Color::Red",
            "-limit",
            "+limit",
            "&LIMIT",
            "*limit",
            "!flag",
            "n+1",
            "x∷[]",
        ] {
            assert!(reads_as_a_value(bad), "expected value-like: {bad}");
        }
    }

    #[test]
    fn ordinary_pattern_names_are_allowed() {
        for ok in [
            "n",
            "N",
            "limit",
            "limit_2",
            "Limit",
            "_LIMIT",
            "0<n",
            "1≤n",
            "2n",
            "3rd",
            "n'",
            "a-b",
            "None-found",
            "◌+◌",
            "x",
            "_",
        ] {
            assert!(!reads_as_a_value(ok), "unexpected false positive: {ok}");
        }
    }
}
