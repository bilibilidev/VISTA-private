# VISTA / ARC-AGI-3 harness patterns

Prefer reusable mechanisms over benchmark-specific patches.

## Reusable improvement patterns

- **Ground every action in evidence.** Require a concise expectation before
  `play`, then compare it with the returned observation and update the model.
- **Make visual inspection deliberate.** Use `inspect` / `read_pixels` for
  ambiguous geometry; record only durable conclusions in `GUIDE.md`.
- **Separate durable and working memory.** `GUIDE.md` holds stable rules;
  `WORKING.md` holds hypotheses, measurements and open questions.
- **Close loops after level changes.** Re-read the new level state, update the
  model, and only then choose the next action.
- **Recover without resetting history.** On ambiguity or a repeated action,
  inspect the last result, update `WORKING.md`, and continue from the current
  state.
- **Keep context compact.** Summarize stale level-local detail; preserve
  cross-level rules and failure causes.
- **Use tool output formats that are easy to reason over.** Prefer compact,
  labeled observations over dumping raw arrays.

## Anti-patterns

- hardcoded game names, level numbers, pixel coordinates, colors or action
  sequences;
- reading `environment_files/`, `runs/`, manifests, recordings or scorecards;
- bypassing `GameController.play` or the MCP bridge;
- changing scoring, action budgets, timeouts or retry limits;
- deleting `inspect` / `read_pixels` / `history` without a replacement;
- adding unbounded retry loops or "keep trying" behavior without an exit;
- editing backend/provider/credential plumbing;
- claiming a new structural component while the diff only changes prose.
