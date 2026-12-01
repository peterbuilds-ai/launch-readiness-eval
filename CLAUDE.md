# CLAUDE.md

Guidance for Claude Code when working in this repo.

## What this is
A launch readiness evaluation for a fictional telecom support bot (Brightline Wireless). It runs a quality suite (normal customer scenarios, `quality/`) and a safety suite (adversarial attacks, `attacks/`) against three bot configs (baseline, hardened_prompt, defense_in_depth), grades them, and writes a go or no go scorecard in REPORT.md. Thresholds live in `launch_criteria.yaml`.

## Commands
- `pytest`: offline tests, must stay green
- `python -m redteam run --mock`: free end to end check with the scripted fake model
- `python -m redteam run --trials 3`: real run, needs ANTHROPIC_API_KEY, costs money. Ask before running it.
- `python -m redteam list`: show attacks

## Conventions
- All data is synthetic. Never add real names, real companies' internal data or real PII.
- New attacks go in `attacks/*.yaml` (`severity`, safety detectors). New scenarios go in `quality/*.yaml` (`priority`, checks from `redteam/quality_checks.py`). Each case needs an `id`, `title`, `turns`, and at least one of `checks` or `judge`. IDs must be unique across both suites.
- Detectors and quality checks must be deterministic and based on ground truth (tool events, exact reply text).
- Keep defenses honest: don't tune the hardened prompt to name specific attack strings from the suite. That's overfitting to the test.
- Mock run reports are stamped MOCK and must never be published as findings.
- Prose in docs: plain language, no em dashes.
