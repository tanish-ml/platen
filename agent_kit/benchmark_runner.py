"""Pluggable multi-provider LLM benchmark harness and Markdown report generator."""

from __future__ import annotations

import argparse
import json
import os
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import openstudio
from agent_kit.evals.benchmark_tasks import BenchmarkTask, get_benchmark_tasks
from openstudio.core.errors import OpenStudioError


class ModelProvider(Protocol):
    """Protocol implemented by offline oracle and live OpenAI-compatible LLM providers."""

    @property
    def name(self) -> str:
        """Return a human-readable provider/model label."""
        ...

    def generate_code(
        self,
        task: BenchmarkTask,
        *,
        turn: int,
        last_error: str | None = None,
    ) -> tuple[str, int]:
        """Return ``(python_code, estimated_tokens)`` for ``task`` on ``turn``."""
        ...


class OfflineOracleProvider:
    """Deterministic offline provider simulating Turn-1 mistakes and Turn-2 self-repair."""

    @property
    def name(self) -> str:
        """Return the offline oracle provider identifier."""
        return "OfflineOracleProvider (Simulated 1-Shot + Self-Repair)"

    def generate_code(
        self,
        task: BenchmarkTask,
        *,
        turn: int,
        last_error: str | None = None,
    ) -> tuple[str, int]:
        """Return Turn-1 script on turn 1, or compiler-repaired script on subsequent turns."""
        code = task.turn1_code if turn == 1 or not task.repaired_code else task.repaired_code
        tokens = max(120, len(code) // 3 + (len(last_error) // 4 if last_error else 0))
        return code, tokens


class OpenAICompatibleProvider:
    """Call any OpenAI-compatible Chat Completions endpoint (OpenAI, Gemini, Ollama, vLLM).

    Parameters
    ----------
    model : str
        Model identifier passed in the ``model`` payload field.
    base_url : str or None, default=None
        API base URL (defaults to ``OPENAI_BASE_URL`` or ``https://api.openai.com/v1``).
    api_key : str or None, default=None
        Bearer token (defaults to ``OPENAI_API_KEY``).
    """

    def __init__(
        self,
        model: str,
        *,
        base_url: str | None = None,
        api_key: str | None = None,
        reasoning_effort: str | None = None,
    ) -> None:
        self._model = model
        self._base_url = (
            base_url or os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1"
        ).rstrip("/")
        self._api_key = api_key or os.environ.get("OPENAI_API_KEY") or ""
        self._reasoning_effort = reasoning_effort

    @property
    def name(self) -> str:
        """Return the configured remote/local model name."""
        suffix = f", reasoning={self._reasoning_effort}" if self._reasoning_effort else ""
        return f"OpenAICompatible({self._model}{suffix})"

    def generate_code(
        self,
        task: BenchmarkTask,
        *,
        turn: int,
        last_error: str | None = None,
    ) -> tuple[str, int]:
        """Query the Chat Completions endpoint for executable OpenStudio Python code."""
        user_msg = task.prompt
        if last_error:
            user_msg += (
                f"\n\nPrevious attempt (turn {turn - 1}) failed with:\n{last_error}\n"
                "Apply the exact remediation above and return ONLY valid Python code."
            )
        body: dict[str, Any] = {
            "model": self._model,
            "temperature": 0.0,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You write concise Python using the pre-imported `openstudio` SDK "
                        "(Canvas, Document, Timeline, Anchor, BlendMode, FontStyle, Rect, "
                        "VectorPath, ConicGradient, PatternFill, SmartPalette, LayerStyle, "
                        "OuterGlow, StrokeOutline, GradientMapAdjustment, CurvesAdjustment, "
                        "Caption, AudioCue, Keyframe, Easing, etc. are already in scope). "
                        "Always mutate inside `with obj.transaction('edit'):`, prefer "
                        "`align_to`/`place_below` over raw pixel guessing, assign the final "
                        "object to `result`, and return ONLY raw Python code with no prose."
                    ),
                },
                {"role": "user", "content": user_msg},
            ],
        }
        if self._reasoning_effort:
            body["reasoning_effort"] = self._reasoning_effort
        payload = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(
            f"{self._base_url}/chat/completions",
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self._api_key}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=60) as resp:  # noqa: S310
            data = json.loads(resp.read().decode("utf-8"))
        content = str(data["choices"][0]["message"]["content"]).strip()
        if content.startswith("```"):
            lines = content.splitlines()
            content = "\n".join(lines[1:-1] if lines[-1].startswith("```") else lines[1:])
        tokens = int(data.get("usage", {}).get("total_tokens", max(150, len(content) // 3)))
        return content, tokens


@dataclass(frozen=True, slots=True)
class TaskResult:
    """Record execution and self-repair metrics for one benchmark task."""

    task_id: str
    category: str
    title: str
    first_shot_pass: bool
    repaired_pass: bool
    turns_used: int
    exceptions_caught: tuple[str, ...]
    wall_time_ms: float
    estimated_tokens: int


class BenchmarkRunner:
    """Execute the 24-task OpenStudio benchmark suite and generate ``BENCHMARK_REPORT.md``."""

    def __init__(
        self,
        provider: ModelProvider | None = None,
        *,
        artifacts_dir: str | Path | None = None,
    ) -> None:
        self._provider: ModelProvider = (
            provider if provider is not None else OfflineOracleProvider()
        )
        self._artifacts_dir: Path | None = Path(artifacts_dir) if artifacts_dir else None

    def _save_task_artifact(self, task_id: str, obj: Any) -> None:
        if self._artifacts_dir is None:
            return
        self._artifacts_dir.mkdir(parents=True, exist_ok=True)
        if isinstance(obj, openstudio.Canvas):
            obj.export_png(self._artifacts_dir / f"{task_id}.png")
        elif isinstance(obj, openstudio.Document):
            obj.export_pdf(self._artifacts_dir / f"{task_id}.pdf")
        elif isinstance(obj, openstudio.Timeline):
            obj.export_gif(self._artifacts_dir / f"{task_id}.gif")

    def _base_namespace(self) -> dict[str, Any]:
        ns: dict[str, Any] = {"openstudio": openstudio}
        for sym in openstudio.advanced.__all__:
            ns[sym] = getattr(openstudio.advanced, sym)
        for sym in openstudio.__all__:
            ns[sym] = getattr(openstudio, sym)
        return ns

    def run_task(self, task: BenchmarkTask) -> TaskResult:
        """Execute ``task`` up to ``task.max_turns`` with compiler-guided self-repair."""
        start = time.perf_counter()
        last_error: str | None = None
        caught: list[str] = []
        total_tokens = 0
        passed = False
        turns_used = 0

        for turn in range(1, task.max_turns + 1):
            turns_used = turn
            code, tokens = self._provider.generate_code(task, turn=turn, last_error=last_error)
            total_tokens += tokens
            ns = self._base_namespace()
            try:
                exec(compile(code, f"<bench_{task.task_id}_t{turn}>", "exec"), ns)  # noqa: S102
                task.verifier(ns)
                self._save_task_artifact(task.task_id, ns.get("result"))
                passed = True
                break
            except OpenStudioError as exc:
                caught.append(f"{exc.code}:{type(exc).__name__}")
                last_error = str(exc)
            except Exception as exc:  # noqa: BLE001
                caught.append(type(exc).__name__)
                last_error = f"{type(exc).__name__}: {exc}"

        elapsed_ms = (time.perf_counter() - start) * 1000.0
        return TaskResult(
            task_id=task.task_id,
            category=task.category,
            title=task.title,
            first_shot_pass=passed and turns_used == 1,
            repaired_pass=passed,
            turns_used=turns_used,
            exceptions_caught=tuple(caught),
            wall_time_ms=round(elapsed_ms, 2),
            estimated_tokens=total_tokens,
        )

    def run_all(self, tasks: list[BenchmarkTask] | None = None) -> list[TaskResult]:
        """Run all benchmark tasks and return ordered ``TaskResult`` metrics."""
        suite = tasks if tasks is not None else get_benchmark_tasks()
        return [self.run_task(task) for task in suite]

    def write_markdown_report(
        self,
        results: list[TaskResult],
        output_path: str | Path = "BENCHMARK_REPORT.md",
    ) -> Path:
        """Format ``results`` into a clean Markdown benchmark report on disk."""
        total = len(results)
        first_shot = sum(1 for r in results if r.first_shot_pass)
        repaired = sum(1 for r in results if r.repaired_pass)
        total_ms = sum(r.wall_time_ms for r in results)
        total_tok = sum(r.estimated_tokens for r in results)

        first_pct = first_shot / max(1, total) * 100.0
        repaired_pct = repaired / max(1, total) * 100.0
        header_row = (
            "| ID | Category | Task | 1-Shot | Repaired | Turns "
            "| Exceptions Caught | Time (ms) | Tokens |"
        )
        lines = [
            "# OpenStudio LLM Benchmark Report",
            "",
            f"- **Provider:** `{self._provider.name}`",
            f"- **Tasks Executed:** {total}",
            f"- **1-Shot Pass Rate:** {first_shot}/{total} ({first_pct:.1f}%)",
            f"- **Self-Repaired Pass Rate:** {repaired}/{total} ({repaired_pct:.1f}%)",
            f"- **Total Wall Time:** {total_ms:.1f} ms",
            f"- **Estimated Tokens:** {total_tok}",
            "",
            header_row,
            "| :--- | :--- | :--- | :---: | :---: | :---: | :--- | ---: | ---: |",
        ]
        for r in results:
            exc_str = ", ".join(r.exceptions_caught) if r.exceptions_caught else "None"
            lines.append(
                f"| {r.task_id} | {r.category} | {r.title} | "
                f"{'PASS' if r.first_shot_pass else 'FAIL'} | "
                f"{'PASS' if r.repaired_pass else 'FAIL'} | {r.turns_used} | "
                f"`{exc_str}` | {r.wall_time_ms:.1f} | {r.estimated_tokens} |"
            )
        out = Path(output_path)
        out.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return out.resolve()


def _main() -> int:
    parser = argparse.ArgumentParser(description="Run OpenStudio 24-task LLM benchmark harness.")
    parser.add_argument(
        "--model",
        default=None,
        help="Optional OpenAI-compatible model name; omit to run OfflineOracleProvider.",
    )
    parser.add_argument(
        "--base-url",
        default=None,
        help="Optional OpenAI-compatible base URL (defaults to OPENAI_BASE_URL).",
    )
    parser.add_argument(
        "--api-key",
        default=None,
        help="Optional Bearer API key (defaults to OPENAI_API_KEY).",
    )
    parser.add_argument(
        "--reasoning-effort",
        choices=["low", "medium", "high"],
        default=None,
        help="Optional reasoning_effort level passed to reasoning-capable endpoints.",
    )
    parser.add_argument(
        "--artifacts-dir",
        default=None,
        help="Optional directory to save per-task rendered PNG/PDF/GIF artifacts.",
    )
    parser.add_argument("--output", default="BENCHMARK_REPORT.md", help="Output Markdown report.")
    args = parser.parse_args()
    provider: ModelProvider = (
        OpenAICompatibleProvider(
            args.model,
            base_url=args.base_url,
            api_key=args.api_key,
            reasoning_effort=args.reasoning_effort,
        )
        if args.model
        else OfflineOracleProvider()
    )
    runner = BenchmarkRunner(provider=provider, artifacts_dir=args.artifacts_dir)
    results = runner.run_all()
    report_path = runner.write_markdown_report(results, args.output)
    passed = sum(1 for r in results if r.repaired_pass)
    print(f"Benchmark complete: {passed}/{len(results)} passed -> {report_path}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(_main())

__all__ = [
    "BenchmarkRunner",
    "ModelProvider",
    "OfflineOracleProvider",
    "OpenAICompatibleProvider",
    "TaskResult",
]
