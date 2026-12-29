# Texts That AnTT Misread (E302, R89, E172), and More Fixes from Open Rattle

- **RattleX**: `KD-006`, and [`#11`](https://github.com/rattlex-org/rattlex/issues/11) (`P0-04`)
- **AnTT's own record**: the rows of the same names in [`soundness-record.md`](../../../antt/docs/soundness-record.md)
- **Origin of the fixes**: [`NOTICE`](../../../NOTICE) lists the commits and their authors
- **Details**: the [audit log](../../../docs/audit_logs/2026-12-24-antt-readings.md)

| Fault | What AnTT accepted before | Test that it no longer does |
| :--- | :--- | :--- |
| E302 | "1 is 0": `package` and a block named `«package»` were one | `test_a_block_named_package_is_not_the_package` |
| R89 | A chain grouped from the left, where the text says from the right | `test_a_fixity_in_a_mutual_block_is_not_dropped` |
| E172 | Two statements for one text, by the order of its `use` lines | `test_one_operator_has_one_grouping` |
| R101, R111, R131, E280, E281, E288, E307 | One text for each, in `MISREAD`. Its key says what was misread. | `test_the_second_batch_of_fixes` |

These tests are in [`gate2_end_to_end.py`](../../../scripts/gate2_end_to_end.py), and Gate 2 runs them with the `antt` that it built. They fail with the `antt` of before. The other fixes have their own tests in `antt/`:

```bash
cd antt
cargo test -p antt-bytes -p antt-text -p antt-tree -p antt-values -p antt-formats -p antt-judge -p antt-proved
cargo test -p antt-elab --test conflicting_import_fixities --test mutual_block_fixities \
  --test qualified_operators_behind_package --test qualified_operators_in_one_sequence \
  --test unreadable_module_paths
cargo test -p antt-elab --test use_through_type_name --test glob_row_named_like_library \
  --test mounted_behind_applied_module --test shared_type_module_operator
cargo test -p antt --test cli_project_of_the_working_directory --test cli_source_alias
```
