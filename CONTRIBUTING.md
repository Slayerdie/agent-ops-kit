# Contributing

- Every new rule needs at least one BLOCK and one ALLOW case in `tests/test_guard.py`.
- Keep tools dependency-light (bash, python3; PyYAML only for workflow-lint).
- Block messages must name the rule, never echo the matched content.
- Run the three test commands from the root README before opening a pull request.
- Prefer false negatives over false positives that block normal development work, and document them in README "Limits".
