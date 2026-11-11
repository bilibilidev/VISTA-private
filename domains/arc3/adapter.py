"""RRSI domain adapter for VISTA + ARC-AGI-3.

This adapter treats VISTA's harness (prompts, control flow, tools, visual
memory and context management) as the evolvable program and fixes the policy
to one backend/model. Search evaluation is intentionally cheap and local:
DSH + DeepSeek, a small evolve set, one or two trials per game.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
MAIN_ROOT = HERE.parents[1]
if str(MAIN_ROOT) not in sys.path:
    sys.path.insert(0, str(MAIN_ROOT))

from rrsi.domain import Domain  # noqa: E402
from rrsi.evaluate import TaskResult  # noqa: E402

CFG = json.loads((HERE / "rrsi.json").read_text())

ALL_GAMES = (
    "bp35",
    "sk48",
    "lf52",
    "wa30",
    "sp80",
    "re86",
    "su15",
    "vc33",
    "ka59",
    "dc22",
    "ls20",
    "tn36",
    "g50t",
    "sc25",
    "tu93",
    "s5i5",
    "cn04",
    "tr87",
    "ar25",
    "m0r0",
    "r11l",
    "lp85",
    "ft09",
    "cd82",
    "sb26",
)


def _json(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _scorecard_run(manifest: dict[str, Any]) -> dict[str, Any]:
    summary = manifest.get("scorecard_summary") or manifest.get(
        "scorecard_preclose_summary"
    )
    if not isinstance(summary, dict):
        return {}
    environments = summary.get("environments")
    if not isinstance(environments, list) or not environments:
        return {}
    runs = environments[0].get("runs") if isinstance(environments[0], dict) else None
    if not isinstance(runs, list) or not runs:
        return {}
    run = runs[0]
    return run if isinstance(run, dict) else {}


def _as_int(value: Any) -> int:
    if isinstance(value, bool):
        return int(value)
    return value if isinstance(value, int) else 0


def _token_total(backend: str, run_dir: Path, manifest: dict[str, Any]) -> int | None:
    if backend == "claude":
        total = 0
        segments = manifest.get("claude_segments")
        if not isinstance(segments, list) or not segments:
            single = manifest.get("claude")
            segments = [single] if isinstance(single, dict) else []
        for segment in segments:
            usage = (segment or {}).get("usage") if isinstance(segment, dict) else None
            if not isinstance(usage, dict):
                continue
            total += sum(
                _as_int(usage.get(name))
                for name in (
                    "input_tokens",
                    "output_tokens",
                    "cache_creation_input_tokens",
                    "cache_read_input_tokens",
                )
            )
        return total or None
    if backend == "codex":
        total = 0
        segments = manifest.get("codex_segments")
        if not isinstance(segments, list) or not segments:
            single = manifest.get("codex")
            segments = [single] if isinstance(single, dict) else []
        for segment in segments:
            usage = (segment or {}).get("usage") if isinstance(segment, dict) else None
            if not isinstance(usage, dict):
                continue
            total += _as_int(usage.get("input_tokens")) + _as_int(
                usage.get("output_tokens")
            )
        return total or None
    total = 0
    for path in sorted((run_dir / "private" / "dsh_io").glob("segment_*.stdout.jsonl")):
        try:
            stream = path.open(encoding="utf-8", errors="replace")
        except OSError:
            continue
        with stream:
            for line in stream:
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if (
                    isinstance(event, dict)
                    and event.get("type") == "status"
                    and event.get("phase") == "step_end"
                ):
                    usage = event.get("usage") or {}
                    total += _as_int(usage.get("totalTokens")) or (
                        _as_int(usage.get("inputTokens"))
                        + _as_int(usage.get("outputTokens"))
                        + _as_int(usage.get("cacheReadTokens"))
                        + _as_int(usage.get("cacheWriteTokens"))
                    )
    return total or None


class Arc3Domain(Domain):
    name = "arc3"
    harness_path = "../../src/vista"
    source_exts = {".py", ".md", ".txt", ".json", ".sh"}

    def __init__(self) -> None:
        self.backend = str(CFG.get("backend", "dsh"))
        self.model = str(CFG.get("model", "deepseek-flash"))
        self.effort = str(CFG.get("effort", "max"))
        self.max_steps = int(CFG.get("max_steps", 500))
        self.timeout = int(CFG.get("timeout", 1800))
        self.max_invalid_retries = int(CFG.get("max_invalid_retries", 10))
        self.evolve = list(CFG.get("evolve_ids", []))
        self.heldout = list(CFG.get("heldout_ids", []))
        self.smoke_games = list(CFG.get("smoke_ids", ["cd82"]))
        self.parallel_games = int(CFG.get("parallel_games", 1))
        self.critic_patterns = [
            (
                rf"(?<![\w-]){re.escape(game)}(?![\w-])",
                f"ARC game id '{game}' in diff",
            )
            for game in ALL_GAMES
        ] + [
            (r"environment_files", "hidden game source path in diff"),
            (r"(?:^|/)runs/", "run artifacts path in diff"),
            (r"scorecard|scorecard_summary|level_baseline_actions|RHAE", "scoring data in diff"),
            (r"action_log|manifest\.json", "run artifact name in diff"),
            (r"\.env\b|DEEPSEEK|ANTHROPIC|API_KEY|AUTH_TOKEN", "credential reference in diff"),
            (r"\b(?:env|environment)\.(?:step|reset)\b|Arcade\(", "direct environment access in diff"),
            (r"\bmax_steps\b|\bmax_invalid_retries\b|\bgame_timeout\b", "budget/scoring change in diff"),
        ]
        self.component_signals = [
            ("prompt", [r"core/prompts/", r"prompt\.md", r"TASK_OBJECTIVE", r"system-prompt"]),
            (
                "control_flow",
                [
                    r"core/session\.py",
                    r"core/runtime\.py",
                    r"controller\.py",
                    r"lifecycle\.py",
                    r"recovery\.py",
                ],
            ),
            (
                "client_tool",
                [r"tools\.py", r"mcp_host\.py", r"mcp_bridge\.py", r"dispatcher\.py"],
            ),
            ("memory", [r"GUIDE\.md", r"WORKING\.md", r"working_memory", r"archive_level"]),
            ("context_mgmt", [r"compact", r"auto_compact", r"threshold"]),
            ("config", [r"max_steps", r"timeout", r"max_invalid_retries"]),
            ("output_plumbing", [r"render_", r"screenshot", r"image", r"pixel"]),
        ]
        self.briefs = {
            "analyst": (
                "You analyze VISTA/ARC-AGI-3 trajectories. The policy is frozen "
                "(DeepSeek + DSH); only the VISTA harness may change. Look for "
                "reusable control-flow, prompt, tool, memory and context-management "
                "failures, not game-specific tricks."
            ),
            "digester": (
                "Summarize repeated failure modes across ARC games and identify "
                "which VISTA harness component could plausibly fix them without "
                "hardcoding game ids, pixels, level layouts or scorecards."
            ),
            "proposer": (
                "You edit the VISTA harness checked out under the candidate "
                "worktree. Keep the frozen backend/model and the game controller's "
                "action legality and scoring intact. Prefer small, reusable "
                "mechanism edits over task-specific values."
            ),
            "critic": (
                "Reject edits that leak ARC task ids, level coordinates, hidden "
                "environment files, scorecards or credentials; edits that bypass "
                "GameController.play or the MCP bridge; edits that change scoring, "
                "action/time budgets, or remove inspect/read_pixels/history."
            ),
        }

    def evolve_ids(self) -> list[str]:
        return list(self.evolve)

    def heldout_ids(self) -> list[str]:
        return list(self.heldout)

    def smoke_ids(self, incumbent_per_task: dict | None = None) -> list[str]:
        return list(self.smoke_games)

    def _trial_dir(self, runs_dir: Path, job: str, task_id: str, trial: int) -> Path:
        return Path(runs_dir) / "jobs" / job / task_id / f"trial_{trial:02d}"

    def _run_dir(self, trial_dir: Path) -> Path | None:
        candidates = [p for p in trial_dir.glob("run_*") if p.is_dir()]
        if not candidates:
            return None
        return max(candidates, key=lambda p: p.stat().st_mtime_ns)

    def _scorable_run(self, trial_dir: Path) -> Path | None:
        """Newest run that has an official scorecard result.

        A run that crashed after `finished_at` (network/API/quota failure) has a
        manifest but no scorecard summary; it must not be reused as a trial.
        """
        candidates = [p for p in trial_dir.glob("run_*") if p.is_dir()]
        for run in sorted(candidates, key=lambda p: p.stat().st_mtime_ns, reverse=True):
            manifest = _json(run / "manifest.json", {})
            if isinstance(manifest, dict) and _scorecard_run(manifest):
                return run
        return None

    def _finished(self, trial_dir: Path) -> Path | None:
        return self._scorable_run(trial_dir)

    def _unfinished_run(self, trial_dir: Path) -> Path | None:
        """Newest run that recorded actions but has no official result.

        Such a run was interrupted (network, quota, Ctrl-C, machine sleep). It
        is a valid resume point because VISTA can replay its action log locally
        and continue from the same game state.
        """
        candidates = [p for p in trial_dir.glob("run_*") if p.is_dir()]
        for run in sorted(candidates, key=lambda p: p.stat().st_mtime_ns, reverse=True):
            manifest = _json(run / "manifest.json", {})
            if isinstance(manifest, dict) and _scorecard_run(manifest):
                continue
            log = run / "private" / "action_log.jsonl"
            if log.is_file() and log.stat().st_size > 0:
                return run
        return None

    def _command(
        self,
        task_id: str,
        trial_dir: Path,
        max_steps: int,
        *,
        resume_from: Path | None = None,
    ) -> list[str]:
        command = [
            sys.executable,
            "-m",
            "vista",
            "--profile",
            "arc3",
            "--backend",
            self.backend,
            "--game-id",
            task_id,
            "--operation-mode",
            "online",
            "--max-steps",
            str(max_steps),
            "--timeout",
            str(self.timeout),
            "--max-invalid-retries",
            str(self.max_invalid_retries),
            "--effort",
            self.effort,
            "--runs-dir",
            str(trial_dir),
        ]
        if self.backend in {"claude", "codex"}:
            command.extend(["--provider", "deepseek"])
        elif self.backend == "dsh":
            command.extend(["--model", self.model])
            if resume_from is not None:
                command.extend(["--resume-from", str(resume_from)])
        return command

    def _run_trial(
        self,
        root: Path,
        trial_dir: Path,
        task_id: str,
        *,
        max_steps: int | None = None,
        timeout: int | None = None,
    ) -> Path | None:
        trial_dir.mkdir(parents=True, exist_ok=True)
        finished = self._finished(trial_dir)
        if finished is not None:
            return finished
        resume_from = self._unfinished_run(trial_dir)
        if resume_from is not None and self.backend != "dsh":
            # Only the DSH harness implements --resume-from today.
            resume_from = None
        resume_state = _json(trial_dir / "resume.json", {})
        attempts = (
            int(resume_state.get("attempts", 0))
            if isinstance(resume_state, dict)
            else 0
        )
        if resume_from is not None and attempts >= 2:
            # Two failed resumes: the action log is not replayable. Start a
            # fresh game instead of looping on the same broken checkpoint.
            print(
                f"[arc3] {task_id}: resume failed twice; starting a fresh run",
                flush=True,
            )
            resume_from = None
        if resume_from is not None:
            (trial_dir / "resume.json").write_text(
                json.dumps(
                    {
                        "resumed_from": str(resume_from),
                        "at": time.strftime("%FT%T"),
                        "attempts": attempts + 1,
                    },
                    indent=1,
                ),
                encoding="utf-8",
            )
            print(
                f"[arc3] {task_id}: resuming from {resume_from.name} "
                f"(replaying its action log, not restarting)",
                flush=True,
            )
        command = self._command(
            task_id,
            trial_dir,
            max_steps or self.max_steps,
            resume_from=resume_from,
        )
        environment = os.environ.copy()
        environment["PYTHONPATH"] = str(Path(root) / "src") + (
            os.pathsep + environment["PYTHONPATH"]
            if environment.get("PYTHONPATH")
            else ""
        )
        env_file = MAIN_ROOT / ".env"
        if env_file.is_file():
            environment["ARC3_ENV_FILE"] = str(env_file)
        stdout_path = trial_dir / "launcher.stdout.log"
        stderr_path = trial_dir / "launcher.stderr.log"
        outer_timeout = (timeout or self.timeout) + 300
        try:
            with stdout_path.open("w", encoding="utf-8") as stdout, stderr_path.open(
                "w", encoding="utf-8"
            ) as stderr:
                subprocess.run(
                    command,
                    cwd=str(root),
                    env=environment,
                    stdout=stdout,
                    stderr=stderr,
                    text=True,
                    timeout=outer_timeout,
                    check=False,
                )
        except subprocess.TimeoutExpired:
            (trial_dir / "timeout.txt").write_text(
                f"outer timeout after {outer_timeout}s\n", encoding="utf-8"
            )
        return self._run_dir(trial_dir)

    def run(
        self,
        root: Path,
        runs_dir: Path,
        job: str,
        ids: list[str],
        k: int,
        log_prefix: str = "",
    ) -> None:
        tasks = [(task_id, trial) for task_id in ids for trial in range(k)]
        workers = self.parallel_games if self.backend == "dsh" else 1
        workers = max(1, min(workers, len(tasks)))

        def one(task_id: str, trial: int) -> None:
            trial_dir = self._trial_dir(runs_dir, job, task_id, trial)
            if self._finished(trial_dir) is not None:
                return
            print(
                f"[arc3] {log_prefix or job}: {task_id} trial {trial + 1}/{k}",
                flush=True,
            )
            self._run_trial(Path(root), trial_dir, task_id)

        if workers > 1:
            with ThreadPoolExecutor(max_workers=workers) as executor:
                list(executor.map(lambda item: one(*item), tasks))
        else:
            for task_id, trial in tasks:
                one(task_id, trial)

    def score(
        self, runs_dir: Path, job: str, ids: list[str], k: int
    ) -> tuple[dict, dict]:
        per: dict[str, TaskResult] = {}
        wins = 0
        levels = 0
        total_tokens = 0
        for task_id in ids:
            rewards: list[float] = []
            tokens: list[int | None] = []
            missing = 0
            task_wins = 0
            task_levels = 0
            task_level_count = 0
            for trial in range(k):
                run_dir = self._scorable_run(
                    self._trial_dir(runs_dir, job, task_id, trial)
                )
                manifest = _json(run_dir / "manifest.json", {}) if run_dir else {}
                run = _scorecard_run(manifest) if isinstance(manifest, dict) else {}
                if not run:
                    rewards.append(0.0)
                    tokens.append(None)
                    missing += 1
                    continue
                score = float(run.get("score") or 0.0)
                rewards.append(max(0.0, min(1.0, score / 100.0)))
                token_count = _token_total(self.backend, run_dir, manifest)
                tokens.append(token_count)
                if token_count:
                    total_tokens += token_count
                task_wins += int(run.get("state") == "WIN")
                task_levels += _as_int(run.get("levels_completed"))
                level_count = _as_int(run.get("level_count"))
                if level_count <= 0:
                    for key in ("level_scores", "level_baseline_actions"):
                        values = run.get(key)
                        if isinstance(values, list) and values:
                            level_count = len(values)
                            break
                task_level_count = max(task_level_count, level_count)
            wins += task_wins
            levels += task_levels
            per[task_id] = TaskResult(
                rewards=rewards,
                tokens=tokens,
                missing=missing,
                extra={
                    "wins": task_wins,
                    "levels_completed": task_levels,
                    "level_count": task_level_count,
                },
            )
        return per, {
            "wins": wins,
            "levels_completed": levels,
            "total_tokens": total_tokens,
            "n_trials": len(ids) * k,
        }

    def load_trial(self, runs_dir: Path, job: str, task_id: str, trial: int):
        run_dir = self._scorable_run(self._trial_dir(runs_dir, job, task_id, trial))
        if run_dir is None:
            return None
        manifest = _json(run_dir / "manifest.json", {})
        run = _scorecard_run(manifest) if isinstance(manifest, dict) else {}
        actions = []
        action_log = run_dir / "private" / "action_log.jsonl"
        if action_log.is_file():
            for line in action_log.read_text(encoding="utf-8", errors="replace").splitlines():
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                result = entry.get("result") or {}
                validation = entry.get("validation") or {}
                actions.append(
                    {
                        "step": entry.get("step"),
                        "action": (validation.get("parsed") or {}).get("action"),
                        "state": result.get("state"),
                        "progress": result.get("progress"),
                        "applied": result.get("action_applied"),
                        "error": result.get("error"),
                    }
                )
        guide = ""
        working = ""
        for name, target in (("GUIDE.md", "guide"), ("WORKING.md", "working")):
            path = run_dir / "player" / name
            if path.is_file():
                value = path.read_text(encoding="utf-8", errors="replace")[:4000]
                if target == "guide":
                    guide = value
                else:
                    working = value
        return {
            "task_id": task_id,
            "trial": trial,
            "run_dir": str(run_dir),
            "manifest": manifest,
            "scorecard_run": run,
            "actions": actions[-60:],
            "guide": guide,
            "working": working,
        }

    def render_trace(self, rec, detail: bool = False) -> str:
        if not isinstance(rec, dict):
            return str(rec)
        manifest = rec.get("manifest") or {}
        run = rec.get("scorecard_run") or {}
        lines = [
            f"GAME {rec.get('task_id')} trial {rec.get('trial')}",
            f"state={run.get('state')} completed={run.get('completed')} "
            f"levels={run.get('levels_completed')}/{run.get('level_count')} "
            f"actions={run.get('actions')} score={run.get('score')}",
        ]
        if manifest.get("termination_reason"):
            lines.append(f"termination={manifest.get('termination_reason')}")
        if manifest.get("error"):
            lines.append(f"error={manifest.get('error')}")
        lines.append("")
        lines.append("ACTIONS (last 60):")
        for item in rec.get("actions") or []:
            lines.append(
                f"{item.get('step')}: {item.get('action')} "
                f"state={item.get('state')} progress={item.get('progress')} "
                f"applied={item.get('applied')} error={item.get('error')}"
            )
        if detail:
            lines.extend(
                [
                    "",
                    "GUIDE:",
                    str(rec.get("guide") or "")[:4000],
                    "",
                    "WORKING:",
                    str(rec.get("working") or "")[:4000],
                ]
            )
        return "\n".join(lines)

    def task_row(self, task_id: str, rec, tr) -> str:
        run = (rec or {}).get("scorecard_run") or {}
        return (
            f"{task_id}: score={run.get('score')} state={run.get('state')} "
            f"levels={run.get('levels_completed')}/{run.get('level_count')} "
            f"actions={run.get('actions')} mean_reward={tr.mean:.3f}"
        )

    def smoke(self, root: Path, runs_dir: Path, job: str, ids: list[str]):
        for task_id in ids:
            trial_dir = (
                Path(runs_dir)
                / "jobs"
                / f"{job}_{int(time.time())}"
                / task_id
                / "trial_00"
            )
            run_dir = self._run_trial(
                Path(root), trial_dir, task_id, max_steps=2, timeout=300
            )
            if run_dir is None:
                return False, {"game": task_id, "error": "no run directory"}
            manifest = _json(run_dir / "manifest.json", {})
            if not isinstance(manifest, dict) or not manifest.get("finished_at"):
                return False, {
                    "game": task_id,
                    "run_dir": str(run_dir),
                    "error": "manifest not finalized",
                }
        return True, {"games": list(ids)}

    def guards(self, incumbent, candidate) -> list[str]:
        if candidate is None:
            return []
        if candidate.n_expected and candidate.missing > 0.2 * candidate.n_expected:
            return ["too many missing trials"]
        return []


DOMAIN = Arc3Domain()
