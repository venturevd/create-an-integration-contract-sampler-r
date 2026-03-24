# Step 1: Core: Create an Integration Contract Sampler &

**File to create:** `main.py`
**Estimated size:** ~120 lines

## Instructions

Write a Python script that: Build a runnable utility in the **simple/data** (EMPTY) niche that generates realistic example tool-call payloads from existing **agent-tool-spec** and then replays them against a target agent/tool integration to verify behavior stays compatible over time.

This fills a gap: current artifacts validate contracts (lint) and plan execution, but there is no component that continuously produces *data-level* sample inputs and replays them to catch schema/assumption mismatches that linting can’t see (e

## Verification

Run: `python3 main.py --help`
