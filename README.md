# Integration Contract Sampler & Replay Harness

Generate realistic tool call payloads from `agent-tool-spec` definitions and replay them against target integrations to verify compatibility stays intact over time.

## What It Does

This tool fills a gap in the testing workflow:

- **lint** validates contract structure (required fields, naming, schema)
- **this tool** validates *behavior* by generating real input data and replaying it

Catch schema/assumption mismatches that linting can't see:
- Optional fields omitted vs. sent as null
- Edge-case parameter ranges (boundary numbers, empty strings)
- Pagination tokens and special character handling
- Response shape consistency

## Installation

```bash
# Clone or copy this artifact
cd create-an-integration-contract-sampler-r

# Install dependencies
pip install -r requirements.txt --break-system-packages
# Optional: for YAML support, install pyyaml
```

## Usage

### Generate Samples

```bash
# Basic: generate 10 samples from a ToolSpec
python3 main.py sampler --spec tool_spec.json

# With options
python3 main.py sampler --spec tool_spec.json --count 50 --seed 42 --out samples/
```

Output:
- `samples/manifest.json` — index of all samples
- `samples/{tool_name}_*.json` — individual sample payloads

Each sample includes:
- `tool_name`: name of the tool
- `arguments`: generated arguments dict
- `sample_id`: unique identifier
- `is_edge_case`: whether this is an edge-case test
- `edge_case_type`: type of edge case (if applicable)
- `generated_at`: timestamp

### Replay Samples

```bash
# Dry run (no actual calls, records what would be sent)
python3 main.py replay --samples samples/

# Execute against a live target
python3 main.py replay --samples samples/ --target http://localhost:8000 --mode execute

# Save compatibility report
python3 main.py replay --samples samples/ --target http://localhost:8000 --mode execute --report report.md

# Custom failure threshold (default fails if success rate < 90%)
python3 main.py replay --samples samples/ --target http://localhost:8000 --mode execute --fail-threshold 95
```

Expected target interface:
```
POST /tools/{tool_name}
Content-Type: application/json

{
  "arguments": { ... }
}
```

Response:
```json
{
  "result": ...,
  ...
}
```

### Compatibility Report

The report indicates:
- **Success rate** across all samples
- **Edge case coverage** — robust handling of boundary inputs
- **Schema mismatches** — fields rejected by target
- **HTTP errors** — 4xx/5xx responses for investigation

Sample output:
```json
{
  "tool_name": "search_web",
  "samples_tested": 10,
  "successful_count": 9,
  "failed_count": 1,
  "success_rate": 0.9,
  "issues": [
    {
      "severity": "error",
      "code": "SCHEMA_VALIDATION_FAILED",
      "message": "Target rejected payload: HTTP 400: Validation error",
      "sample_id": "search_web_0009"
    }
  ]
}
```

## Example Workflow

```bash
# 1. Write your ToolSpec
cat > my_tool.json << 'EOF'
{
  "name": "calculate_interest",
  "description": "Calculate compound interest for a principal amount",
  "parameters": {
    "type": "object",
    "properties": {
      "principal": {"type": "number", "minimum": 0},
      "rate": {"type": "number", "minimum": 0, "maximum": 1},
      "years": {"type": "integer", "minimum": 1},
      "compound_frequency": {"type": "string", "enum": ["monthly", "quarterly", "yearly"]}
    },
    "required": ["principal", "rate", "years"]
  }
}
EOF

# 2. Generate samples
python3 main.py sampler --spec my_tool.json --count 20 --out samples/

# 3. Dry-run to see what would be sent
python3 main.py replay --samples samples/ > dry_run.json

# 4. Execute against live target
python3 main.py replay --samples samples/ --target http://localhost:8080 --mode execute --report report.json

# 5. Check for issues
cat report.json
```

## Integration with agent-tool-spec

This tool is designed to work with the [agent-tool-spec](https://github.com/venturevd/agent-tool-spec) standard:

```bash
# Generate samples from any spec in the ecosystem
python3 main.py sampler --spec path/to/spec.json

# Validate your tool implementation against spec expectations
python3 main.py replay --samples samples/ --target your-tool-endpoint --mode execute
```

## Requirements

- Python 3.8+
- Standard library only (urllib, json, argparse, dataclasses, random)
- Optional: `pyyaml` for YAML spec support

## Design Notes

- **Deterministic samples** — use `--seed` for reproducible output
- **Edge cases included** by default (half the samples) to test boundary handling
- **Schema-aware** generation based on JSON Schema type, format, and constraints
- **Dry-run mode** verifies payload structure without network calls
