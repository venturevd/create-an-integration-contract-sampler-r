#!/usr/bin/env python3
"""
contract-sampler — Integration Contract Sampler & Replay Harness

Generate realistic tool call payloads from agent-tool-spec definitions
and replay them against target integrations to verify compatibility.

Usage:
    contract-sampler sampler --spec spec.json --samples samples/
    contract-sampler replay --samples samples/ --mode dry-run
    contract-sampler replay --samples samples/ --target http://localhost:8000 --mode execute
"""

from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
from typing import Any

from sampler import PayloadSampler, SampleConfig, GeneratedSample
from replayer import ReplayEngine, ReplayConfig
from reporter import generate_report, CompatibilityReport


def load_spec(spec_path: Path) -> dict[str, Any]:
    """Load and parse a ToolSpec from JSON/YAML."""
    content = spec_path.read_text()

    if spec_path.suffix in {".yaml", ".yml"}:
        try:
            import yaml
            return yaml.safe_load(content) or {}
        except ImportError:
            print("Error: PyYAML not installed. Use: pip install pyyaml --break-system-packages")
            sys.exit(1)
    else:
        return json.loads(content)


def cmd_sampler(args: argparse.Namespace) -> int:
    """Generate sample payloads from a ToolSpec."""
    try:
        spec = load_spec(Path(args.spec))
    except Exception as e:
        print(f"Error loading spec: {e}", file=sys.stderr)
        return 1

    config = SampleConfig(
        count=args.count,
        seed=args.seed,
        include_edge_cases=not args.no_edge_cases,
        output_dir=Path(args.out),
    )

    sampler = PayloadSampler(config)
    samples = sampler.generate_samples(spec)
    output_dir = sampler.save_samples(samples, tool_spec=spec)

    print(f"Generated {len(samples)} samples in {output_dir}/")
    print(f"- Manifest: {output_dir}/manifest.json")

    if config.include_edge_cases:
        edge_count = sum(1 for s in samples if s.is_edge_case)
        print(f"- Edge cases: {edge_count}")
        print(f"- Normal samples: {len(samples) - edge_count}")

    return 0


def cmd_replay(args: argparse.Namespace) -> int:
    """Replay samples against a target and generate a compatibility report."""
    samples_dir = Path(args.samples)

    if not samples_dir.exists():
        print(f"Error: samples directory not found: {samples_dir}", file=sys.stderr)
        return 1

    if not samples_dir.is_dir():
        print(f"Error: {samples_dir} is not a directory", file=sys.stderr)
        return 1

    # Load the spec if available
    spec_path = samples_dir / "spec.json"
    load_spec_fn = load_spec
    tool_spec = None
    if spec_path.exists():
        try:
            tool_spec = load_spec(spec_path)
        except Exception as e:
            print(f"Warning: could not load spec from {spec_path}: {e}", file=sys.stderr)

    # Create replay config
    replay_config = ReplayConfig(
        mode=args.mode,
        target_host=args.target,
        timeout=args.timeout,
    )

    # Create replay engine and execute
    engine = ReplayEngine(replay_config)
    results = engine.replay_samples(samples_dir)
    summary = engine.get_summary()

    # Display results
    print(json.dumps(summary, indent=2))

    # Generate report if we have results and report path specified
    if args.report and results:
        report = generate_report(
            tool_spec or {"name": "unknown"},
            [],
            [r.__dict__ for r in results],
            summary,
            output_path=args.report,
        )
        print(f"\nCompatibility report saved to: {args.report}")

        # Also print summary to stdout
        print("\n--- Summary ---")
        print(report.to_markdown() if hasattr(report, 'to_markdown') else report.to_json())

    # Return exit code based on success rate if in execute mode
    if args.mode == "execute":
        success_rate = summary["success_rate"]
        threshold = args.fail_threshold / 100.0
        if success_rate < (1 - threshold):
            print(f"\nFailure threshold not met: {success_rate*100:.1f}% < {(1-threshold)*100:.1f}%", file=sys.stderr)
            return 1

    return 0


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Integration Contract Sampler & Replay Harness",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    subparsers = parser.add_subparsers(dest="command", help="Command to execute")

    # Sampler subcommand
    sampler_parser = subparsers.add_parser(
        "sampler",
        help="Generate sample payloads from a ToolSpec"
    )
    sampler_parser.add_argument(
        "--spec", "-s",
        required=True,
        help="Path to ToolSpec JSON or YAML file"
    )
    sampler_parser.add_argument(
        "--count", "-n",
        type=int,
        default=10,
        help="Number of samples to generate"
    )
    sampler_parser.add_argument(
        "--seed",
        type=int,
        help="Random seed for reproducibility"
    )
    sampler_parser.add_argument(
        "--no-edge-cases",
        action="store_true",
        help="Disable edge case generation"
    )
    sampler_parser.add_argument(
        "--out", "-o",
        default="samples",
        help="Output directory (default: samples/)"
    )
    sampler_parser.set_defaults(func=cmd_sampler)

    # Replay subcommand
    replay_parser = subparsers.add_parser(
        "replay",
        help="Replay samples against target and verify compatibility"
    )
    replay_parser.add_argument(
        "--samples",
        required=True,
        help="Directory containing sample JSON files"
    )
    replay_parser.add_argument(
        "--mode",
        choices=["dry-run", "execute"],
        default="dry-run",
        help="Replay mode (default: dry-run)"
    )
    replay_parser.add_argument(
        "--target", "-t",
        help="Target host URL (required for execute mode)"
    )
    replay_parser.add_argument(
        "--timeout",
        type=int,
        default=30,
        help="HTTP timeout in seconds (default: 30)"
    )
    replay_parser.add_argument(
        "--report", "-r",
        help="Path to save compatibility report (JSON or Markdown)"
    )
    replay_parser.add_argument(
        "--fail-threshold",
        type=float,
        default=10.0,
        help="Fail if success rate below this percent (default: 90%%)"
    )
    replay_parser.set_defaults(func=cmd_replay)

    args = parser.parse_args(argv)

    if not args.command:
        parser.print_help()
        return 1

    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
