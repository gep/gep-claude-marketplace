## Task T1

- Step 1, parse the rules of a guidance file: b8e575b. `GuidanceRule` and `GuidanceFile.rules()`; `_structure` and `rules()` share one walk (`_walk`). `problems()` output unchanged (`test_guidance.py` green). A duplicate id keeps only its first rule in `rules()`.
- Step 2, forbidden-phrase list: d1c22c7. `ForbiddenPhrases(text).cases()`; the plan's `(use|run (in)?) light mode` pattern was written as `(use|run( in)?) light mode` so it can match.
- Checks: `test_guidance_rules.py`, `test_guidance.py`, `test_one_class_per_file.py`, `test_forbidden_phrases.py`, `test_no_named_mcp.py` pass; `ruff check` clean.
- Deviations from the plan: none beyond the pattern fix above.
