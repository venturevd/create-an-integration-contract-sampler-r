"""
Reporter — Generate compatibility reports from replay results.

This module analyzes replay data to produce machine-readable and
human-friendly compatibility reports.
"""
from __future__ import annotations
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from datetime import datetime, timezone


@dataclass
class CompatibilityIssue:
    """A compatibility issue discovered during replay."""
    severity: str  # error, warning, info
    code: str
    message: str
    sample_id: str | None = None
    field_path: str | None = None
    expected: Any = None
    actual: Any = None


@dataclass
class CompatibilityReport:
    """Full compatibility analysis report."""
    tool_name: str
    samples_tested: int
    successful_count: int
    failed_count: int
    issues: list[CompatibilityIssue] = field(default_factory=list)
    generated_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    spec_valid: bool = True
    schema_mismatches: int = 0

    def to_dict(self) -> dict[str, Any]:
        """Convert report to dictionary."""
        return {
            "tool_name": self.tool_name,
            "samples_tested": self.samples_tested,
            "successful_count": self.successful_count,
            "failed_count": self.failed_count,
            "success_rate": self.successful_count / self.samples_tested if self.samples_tested > 0 else 0,
            "issues": [
                {
                    "severity": i.severity,
                    "code": i.code,
                    "message": i.message,
                    "sample_id": i.sample_id,
                    "field_path": i.field_path,
                    "expected": i.expected,
                    "actual": i.actual,
                }
                for i in self.issues
            ],
            "generated_at": self.generated_at,
            "spec_valid": self.spec_valid,
            "schema_mismatches": self.schema_mismatches,
        }

    def to_json(self, indent: int = 2) -> str:
        """Serialize report to JSON."""
        return json.dumps(self.to_dict(), indent=indent)

    def to_markdown(self) -> str:
        """Format report as Markdown."""
        lines = [
            f"# Compatibility Report: {self.tool_name}",
            "",
            "## Summary",
            f"- **Samples tested:** {self.samples_tested}",
            f"- **Successful:** {self.successful_count}",
            f"- **Failed:** {self.failed_count}",
            f"- **Success rate:** {self._pct(self.successful_count / self.samples_tested if self.samples_tested > 0 else 0)}",
            f"- **Schema mismatches:** {self.schema_mismatches}",
            "",
        ]

        if self.issues:
            lines.extend([
                "## Issues",
                "",
            ])
            for issue in self.issues:
                lines.extend([
                    f"### [{issue.severity.upper()}] {issue.code}",
                    f"- Sample: {issue.sample_id or 'N/A'}",
                    f"- Message: {issue.message}",
                ])
                if issue.field_path:
                    lines.append(f"- Field: `{issue.field_path}`")
                if issue.expected is not None and issue.actual is not None:
                    lines.append(f"- Expected: `{issue.expected}`")
                    lines.append(f"- Actual: `{issue.actual}`")
                lines.append("")
        else:
            lines.extend([
                "## Result",
                "",
                "**PASS** — No compatibility issues detected.",
                "",
            ])

        lines.append(f"*Generated: {self.generated_at}*")
        return "\n".join(lines)

    def _pct(self, value: float) -> str:
        return f"{value * 100:.1f}%"

    def save(self, output_path: Path | str) -> Path:
        """Save report to file (both JSON and Markdown)."""
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)

        if path.suffix == ".json":
            path.write_text(self.to_json())
        else:
            path.write_text(self.to_markdown())

        return path


class CompatibilityAnalyzer:
    """Analyzes replay results for compatibility issues."""

    def analyze(
        self,
        tool_spec: dict[str, Any],
        samples: list[dict[str, Any]],
        results: list[dict[str, Any]],
        replayer_summary: dict[str, Any]
    ) -> CompatibilityReport:
        """
        Perform full compatibility analysis.

        Args:
            tool_spec: The ToolSpec being tested
            samples: List of sample payloads (from manifest or files)
            results: List of replay results
            replayer_summary: Summary from ReplayEngine

        Returns:
            CompatibilityReport with all findings
        """
        report = CompatibilityReport(
            tool_name=tool_spec.get("name", "unknown"),
            samples_tested=len(results),
            successful_count=sum(1 for r in results if r.get("success", False)),
            failed_count=sum(1 for r in results if not r.get("success", False)),
        )

        # Check for schema validation errors (if we have the spec available)
        # agentool is optional - skip if not available
        try:
            import agentool
            spec = agentool.ToolSpec.from_dict(tool_spec)
            report.spec_valid = True
        except ImportError:
            # agentool not installed - can't validate spec, but continue
            report.spec_valid = True
        except Exception as e:
            report.spec_valid = False
            report.issues.append(CompatibilityIssue(
                severity="error",
                code="SPEC_PARSE_ERROR",
                message=f"Failed to parse spec: {str(e)}",
            ))

        # Analyze each failed result
        schema_mismatches = 0
        for result in results:
            if not result.get("success"):
                error = result.get("error", "Unknown error")
                sample_id = result.get("sample_id", "unknown")

                # Categorize errors
                if "400" in str(result.get("status_code", "")) or "Bad Request" in error:
                    if "schema" in error.lower() or "validation" in error.lower():
                        schema_mismatches += 1
                        report.issues.append(CompatibilityIssue(
                            severity="error",
                            code="SCHEMA_VALIDATION_FAILED",
                            message=f"Target rejected payload: {error}",
                            sample_id=sample_id,
                        ))
                    else:
                        report.issues.append(CompatibilityIssue(
                            severity="warning",
                            code="REQUEST_REJECTED",
                            message=f"Target rejected request: {error}",
                            sample_id=sample_id,
                        ))
                elif "404" in str(result.get("status_code", "")):
                    report.issues.append(CompatibilityIssue(
                        severity="error",
                        code="ENDPOINT_NOT_FOUND",
                        message=f"Tool endpoint not found: {error}",
                        sample_id=sample_id,
                    ))
                elif "500" in str(result.get("status_code", "")) or "Server Error" in error:
                    report.issues.append(CompatibilityIssue(
                        severity="warning",
                        code="SERVER_ERROR",
                        message=f"Target returned server error: {error}",
                        sample_id=sample_id,
                    ))
                elif "timeout" in error.lower() or "timed out" in error.lower():
                    report.issues.append(CompatibilityIssue(
                        severity="info",
                        code="REQUEST_TIMEOUT",
                        message=f"Request timed out: {error}",
                        sample_id=sample_id,
                    ))
                else:
                    report.issues.append(CompatibilityIssue(
                        severity="warning",
                        code="UNKNOWN_ERROR",
                        message=f"Unexpected error: {error}",
                        sample_id=sample_id,
                    ))

        report.schema_mismatches = schema_mismatches

        # Add info-level warnings for edge case patterns
        if replayer_summary.get("edge_cases", {}).get("total", 0) > 0:
            edge_success = replayer_summary["edge_cases"]["successful"]
            edge_total = replayer_summary["edge_cases"]["total"]
            if edge_success == edge_total:
                report.issues.append(CompatibilityIssue(
                    severity="info",
                    code="EDGE_CASES_PASS",
                    message=f"All {edge_total} edge case samples passed — target handles edge inputs robustly",
                ))

        return report


def generate_report(
    tool_spec: dict[str, Any],
    samples: list[dict[str, Any]],
    results: list[dict[str, Any]],
    replayer_summary: dict[str, Any],
    output_path: Path | str | None = None
) -> CompatibilityReport:
    """
    Generate and optionally save a compatibility report.

    Args:
        tool_spec: ToolSpec dictionary
        samples: Sample payloads list
        results: Replay results list
        replayer_summary: Summary from ReplayEngine
        output_path: Optional path to save report (auto-detects format)

    Returns:
        The generated CompatibilityReport
    """
    analyzer = CompatibilityAnalyzer()
    report = analyzer.analyze(tool_spec, samples, results, replayer_summary)

    if output_path:
        report.save(output_path)

    return report
