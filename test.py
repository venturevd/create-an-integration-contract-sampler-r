#!/usr/bin/env python3
"""Quick end-to-end test for contract-sampler."""
import subprocess
import sys
import json
from pathlib import Path

def run(cmd):
    print(f"\n$ {cmd}")
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    print(result.stdout)
    if result.stderr:
        print("STDERR:", result.stderr)
    return result.returncode

def main():
    # Clean up any previous test output
    for d in ["test_e2e_samples", "test_e2e_report"]:
        if Path(d).exists():
            subprocess.run(f"rm -rf {d}", shell=True)

    # Step 1: Generate samples
    if run("python3 main.py sampler --spec test_spec.json --count 10 --seed 123 --out test_e2e_samples") != 0:
        print("FAIL: sampler")
        return 1

    # Verify manifest exists
    if not Path("test_e2e_samples/manifest.json").exists():
        print("FAIL: manifest not created")
        return 1

    manifest = json.loads(Path("test_e2e_samples/manifest.json").read_text())
    print(f"Created {len(manifest)} samples")

    # Step 2: Dry-run replay
    if run("python3 main.py replay --samples test_e2e_samples --mode dry-run") != 0:
        print("FAIL: replay dry-run")
        return 1

    # Step 3: Generate markdown report
    if run("python3 main.py replay --samples test_e2e_samples --mode dry-run --report test_e2e_report/report.md") != 0:
        print("FAIL: report generation")
        return 1

    if not Path("test_e2e_report/report.md").exists():
        print("FAIL: report file not created")
        return 1

    report_content = Path("test_e2e_report/report.md").read_text()
    if "PASS" in report_content and "search_web" in report_content:
        print("Report looks correct!")
    else:
        print("FAIL: report content unexpected")
        return 1

    print("\n=== ALL TESTS PASSED ===")
    return 0

if __name__ == "__main__":
    sys.exit(main())
