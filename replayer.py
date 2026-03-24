"""
Replayer — Execute sample tool calls against a target integration.

This module replays generated samples against a tool/agent target
and records request/response pairs for compatibility analysis.
"""
from __future__ import annotations
"""
Replayer — Execute sample tool calls against a target integration.

This module replays generated samples against a tool/agent target
and records request/response pairs for compatibility analysis.
"""
import json
import random
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable
from datetime import datetime, timezone
import urllib.request
import urllib.error
import urllib.parse


@dataclass
class ReplayResult:
    """Result of replaying a single sample."""
    sample_id: str
    success: bool
    response: dict[str, Any] | None = None
    error: str | None = None
    status_code: int | None = None
    duration_ms: int = 0
    request_body: dict[str, Any] | None = None


@dataclass
class ReplayConfig:
    """Configuration for replay execution."""
    mode: str = "dry-run"  # dry-run or execute
    target_host: str | None = None
    timeout: int = 30
    batch_size: int = 10


class TargetAdapter:
    """Base class for target integration adapters."""

    def execute(self, tool_name: str, arguments: dict[str, Any]) -> ReplayResult:
        """Execute a tool call against the target."""
        raise NotImplementedError


class HTTPAdapter(TargetAdapter):
    """HTTP-based target adapter."""

    def __init__(self, host: str, timeout: int = 30):
        self.host = host.rstrip("/")
        self.timeout = timeout

    def execute(self, tool_name: str, arguments: dict[str, Any]) -> ReplayResult:
        """
        Execute tool call via HTTP POST.
        Assumes endpoint at {host}/tools/{tool_name}
        """
        url = f"{self.host}/tools/{urllib.parse.quote(tool_name)}"
        payload = json.dumps({"arguments": arguments}).encode("utf-8")
        headers = {"Content-Type": "application/json"}

        start = time.time()
        try:
            req = urllib.request.Request(
                url,
                data=payload,
                headers=headers,
                method="POST"
            )
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                body = resp.read().decode("utf-8")
                duration = int((time.time() - start) * 1000)

                try:
                    response_data = json.loads(body)
                except json.JSONDecodeError:
                    response_data = {"raw": body}

                return ReplayResult(
                    sample_id="",
                    success=True,
                    response=response_data,
                    status_code=resp.status,
                    duration_ms=duration,
                    request_body=arguments,
                )
        except urllib.error.HTTPError as e:
            duration = int((time.time() - start) * 1000)
            return ReplayResult(
                sample_id="",
                success=False,
                error=f"HTTP {e.code}: {e.reason}",
                status_code=e.code,
                duration_ms=duration,
                request_body=arguments,
            )
        except urllib.error.URLError as e:
            duration = int((time.time() - start) * 1000)
            return ReplayResult(
                sample_id="",
                success=False,
                error=f"Connection error: {str(e.reason)}",
                duration_ms=duration,
                request_body=arguments,
            )
        except Exception as e:
            duration = int((time.time() - start) * 1000)
            return ReplayResult(
                sample_id="",
                success=False,
                error=f"Unexpected error: {str(e)}",
                duration_ms=duration,
                request_body=arguments,
            )


class DryRunAdapter(TargetAdapter):
    """Dry-run adapter that simulates execution without real calls."""

    def __init__(self):
        self._call_log: list[dict[str, Any]] = []

    @property
    def call_log(self) -> list[dict[str, Any]]:
        return self._call_log

    def execute(self, tool_name: str, arguments: dict[str, Any]) -> ReplayResult:
        """Simulate execution with mock response."""
        # Generate a deterministic mock response based on argument schema
        mock_response = {
            "result": f"simulated_result_for_{tool_name}",
            "echo": arguments,
        }
        result = ReplayResult(
            sample_id="",
            success=True,
            response=mock_response,
            duration_ms=random.randint(5, 50),
            request_body=arguments,
        )
        # Log for call log collection
        self._call_log.append({"tool": tool_name, "arguments": arguments})
        return result


class ReplayEngine:
    """Orchestrates replay execution against samples."""

    def __init__(self, config: ReplayConfig):
        """
        Initialize the replay engine.

        Args:
            config: Replay configuration (mode, target, timeout)
        """
        self.config = config
        self.adapter: TargetAdapter = self._create_adapter()
        self.results: list[ReplayResult] = []
        self.call_log: list[dict[str, Any]] = []

    def _create_adapter(self) -> TargetAdapter:
        """Create the appropriate adapter based on config."""
        if self.config.mode == "dry-run":
            return DryRunAdapter()
        elif self.config.target_host:
            return HTTPAdapter(self.config.target_host, self.config.timeout)
        else:
            raise ValueError("target_host required for execute mode")

    def replay_samples(self, samples_dir: Path) -> list[ReplayResult]:
        """
        Replay all samples in the directory.

        Args:
            samples_dir: Path containing sample JSON files and manifest.json

        Returns:
            List of ReplayResult objects with execution outcomes
        """
        manifest_path = samples_dir / "manifest.json"
        if not manifest_path.exists():
            # Fall back to scanning for sample files
            sample_files = list(samples_dir.glob("*.json"))
        else:
            manifest = json.loads(manifest_path.read_text())
            sample_files = [samples_dir / item["file"] for item in manifest]

        results: list[ReplayResult] = []

        for sample_file in sample_files:
            if sample_file.name == "manifest.json":
                continue

            try:
                sample_data = json.loads(sample_file.read_text())
                tool_name = sample_data["tool_name"]
                arguments = sample_data["arguments"]
                sample_id = sample_data["sample_id"]

                result = self.adapter.execute(tool_name, arguments)
                result.sample_id = sample_id

                results.append(result)

                if isinstance(self.adapter, DryRunAdapter):
                    self.call_log.extend(self.adapter.call_log)
                    self.adapter.call_log.clear()

            except Exception as e:
                results.append(ReplayResult(
                    sample_id=sample_file.stem,
                    success=False,
                    error=f"Failed to load sample: {str(e)}"
                ))

        self.results = results
        return results

    def get_summary(self) -> dict[str, Any]:
        """Generate a summary of replay results."""
        total = len(self.results)
        successful = sum(1 for r in self.results if r.success)
        failed = total - successful

        status_codes: dict[int, int] = {}
        edge_case_success = 0
        edge_case_total = 0

        for result in self.results:
            if result.status_code:
                status_codes[result.status_code] = status_codes.get(result.status_code, 0) + 1

        # Edge case tracking would need manifest data - we'll infer from dry-run adapter if available
        if isinstance(self.adapter, DryRunAdapter):
            for call in self.call_log:
                # This is approximate - in real scenarios would read from manifest
                edge_case_total += 1  # All dry-run samples count

        return {
            "total_samples": total,
            "successful": successful,
            "failed": failed,
            "success_rate": successful / total if total > 0 else 0,
            "edge_cases": {
                "total": edge_case_total,
                "successful": edge_case_success,
            },
            "status_codes": status_codes,
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }
