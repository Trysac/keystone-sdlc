# evals

Static, deterministic checks that the framework's contracts hold. No model calls.

## Run
- `python evals/run_evals.py` (add `--json` for machine output). Exit 1 on any failure.
- Cases: `evals/cases/*.json` = `{"suite": str, "cases": [{"id", "type", ...}]}`.

## Case types
- `file_exists` `paths[]`
- `contains` `path`, `all[]`
- `not_matches` `path`, `patterns[]` (regex, multiline)
- `line_equals` `path`, `line`, `text`
- `max_size` `path`, `max_lines`, `max_bytes`
- `json_values` `path`, `values{key/path: value}` (`"__exists__"` = key present)
- `json_list_has` `path`, `key`, `values[]`
- `profile_complete` `profiles[]`
- `no_at_imports` `paths[]`

## Behavioral evals
- Cases are plain JSON so they can seed a `claude plugin eval .` suite later: add `prompt` + `expect` fields per case and map them to the plugin eval schema.
- v1 ships static evals only.
