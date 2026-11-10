# RRSI + VISTA integration (pilot)

This branch vendors the RRSI core into VISTA and adds the ARC-AGI-3 `Domain`
adapter. It is an integration branch: no experiments are started by this
directory, and it is not merged into `main`.

See [USAGE.md](USAGE.md) for the paper-to-code map, branch switching, host vs
VSCode devcontainer instructions, and the commands for later runs.

## Layout

```text
rrsi/                    # RRSI core (Apache-2.0, vendored)
rrsi.py                  # RRSI CLI
domains/arc3/
  adapter.py             # VISTA run/score/trace/smoke/safety adapter
  rrsi.json              # pilot task split and search budget
  SKILL.md               # harness constitution
  PATTERNS.md            # allowed/rejected edit patterns
```

`harness_path` is `../../src/vista`, so RRSI candidate worktrees edit VISTA's
harness, not the RRSI search core.

## Fixed policy

The pilot config fixes `backend=dsh`, `model=deepseek-flash`, `effort=max`,
`max_steps=500`, `timeout=1800`, and `max_invalid_retries=10`. Do not let a
candidate change these in a search round.

## Running later (not started here)

Use the VISTA virtualenv and the private branch:

```bash
git switch feature/rrsi-vista-integration
.venv/bin/python rrsi.py --domain arc3 smoke
.venv/bin/python rrsi.py --domain arc3 baseline
.venv/bin/python rrsi.py --domain arc3 calibrate
.venv/bin/python rrsi.py --domain arc3 run
```

`smoke`, `baseline`, `calibrate`, and `run` all call the ARC API and consume
tokens. They are intentionally not run by this integration commit.

## Search roles

The RRSI proposer/analyst/critic use DeepSeek through the Anthropic-compatible
endpoint when `ANTHROPIC_BASE_URL` is set. The VISTA `.env` already supplies
the credential; the RRSI process reads `ANTHROPIC_AUTH_TOKEN` or
`ANTHROPIC_API_KEY`.

## Scope

This is a pilot adapter. It uses a six-game evolve set, a six-game held-out
set, and `k=1` to keep evaluation cost finite. Full 25-game validation belongs
after the harness search, not inside every RRSI round.
