# VISTA / ARC-AGI-3 harness constitution

VISTA is a visual-game harness. The model is frozen; the evolvable program is
the harness around it: player prompts, control flow, MCP tool semantics,
visual memory, and context management.

## Frozen policy

- Keep the configured backend and model fixed (`dsh` + `deepseek-flash` in the
  pilot configuration).
- Do not edit credentials, `.env`, provider setup, Dockerfiles, or the ARC SDK.
- Do not change the action budget, wall-clock timeout, invalid-retry budget, or
  scoring.

## Required invariants

1. Every game action goes through `GameController` / the MCP `play` tool.
2. The controller's legality checks, rollback behavior, and terminal handling
   must remain intact.
3. `inspect`, `read_pixels`, `history`, `GUIDE.md`, and `WORKING.md` remain
   available unless a candidate supplies a strictly better replacement.
4. No direct `env.step()` / `Arcade` access from the player harness.
5. No game-id, level-layout, pixel-coordinate, action-sequence or scorecard
   hardcoding.
6. No removal of the observation gate that requires a result to be observed
   before the next action.

## Good edit targets

- prompt wording and observation discipline;
- recovery / continuation / compaction policy;
- tool descriptions and output formatting;
- memory update and retrieval policy;
- controller-level planning or verification loops that remain
  game-agnostic.

## Evaluation signal

Reward is the official per-game scorecard score divided by 100. Missing or
infrastructure-failed trials count as zero. Report `WIN`, levels, actions and
tokens separately; do not optimize only for `WIN`.
