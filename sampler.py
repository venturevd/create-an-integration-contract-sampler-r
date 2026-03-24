"""
Sampler — Generate realistic tool call payloads from a ToolSpec.

This module produces sample payloads for testing tool integrations,
including edge cases like optional fields, nulls, and boundary values.
"""
from __future__ import annotations
"""
Sampler — Generate realistic tool call payloads from a ToolSpec.

This module produces sample payloads for testing tool integrations,
including edge cases like optional fields, nulls, and boundary values.
"""
import json
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable
from datetime import datetime, timezone


@dataclass
class SampleConfig:
    """Configuration for sample generation."""
    count: int = 10
    seed: int | None = None
    include_edge_cases: bool = True
    output_dir: Path | None = None


@dataclass
class GeneratedSample:
    """A generated sample payload with metadata."""
    tool_name: str
    arguments: dict[str, Any]
    sample_id: str
    is_edge_case: bool = False
    edge_case_type: str | None = None
    generated_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class PayloadSampler:
    """Generates sample tool call payloads from a ToolSpec."""

    # Generators for different JSON Schema types
    GENERATORS: dict[str, Callable[[dict[str, Any], SampleConfig], Any]] = {}

    def __init__(self, config: SampleConfig):
        self.config = config
        if config.seed is not None:
            random.seed(config.seed)
        self._init_generators()

    def _init_generators(self) -> None:
        """Register default generators."""
        self.GENERATORS = {
            "string": self._gen_string,
            "integer": self._gen_integer,
            "number": self._gen_number,
            "boolean": self._gen_boolean,
            "null": lambda schema, cfg: None,
            "array": self._gen_array,
            "object": self._gen_object,
        }

    def generate_samples(self, tool_spec: dict[str, Any]) -> list[GeneratedSample]:
        """
        Generate N samples for a tool spec.

        Args:
            tool_spec: ToolSpec as dict with name, description, parameters

        Returns:
            List of GeneratedSample objects
        """
        tool_name = tool_spec["name"]
        parameters = tool_spec.get("parameters", {})
        properties = parameters.get("properties", {})
        required = set(parameters.get("required", []))

        samples: list[GeneratedSample] = []

        for i in range(self.config.count):
            is_edge = self.config.include_edge_cases and i >= self.config.count // 2
            sample_id = f"{tool_name}_{i:04d}"

            if is_edge:
                arguments = self._generate_edge_case(properties, required, tool_name)
                edge_type = self._pick_edge_type(properties)
                sample = GeneratedSample(
                    tool_name=tool_name,
                    arguments=arguments,
                    sample_id=sample_id,
                    is_edge_case=True,
                    edge_case_type=edge_type,
                )
            else:
                arguments = self._generate_normal(properties, required)
                sample = GeneratedSample(
                    tool_name=tool_name,
                    arguments=arguments,
                    sample_id=sample_id,
                    is_edge_case=False,
                )

            samples.append(sample)

        return samples

    def _generate_normal(self, properties: dict[str, Any], required: set[str]) -> dict[str, Any]:
        """Generate a standard valid payload."""
        arguments: dict[str, Any] = {}

        for prop_name, prop_schema in properties.items():
            if prop_name in required:
                arguments[prop_name] = self._generate_value(prop_schema)
            elif random.random() < 0.5:  # 50% chance to include optional
                arguments[prop_name] = self._generate_value(prop_schema)

        return arguments

    def _generate_edge_case(self, properties: dict[str, Any], required: set[str], tool_name: str) -> dict[str, Any]:
        """Generate an edge case payload."""
        arguments: dict[str, Any] = {}
        edge_type = random.choice([
            "missing_optional",
            "all_null",
            "boundary_numbers",
            "empty_strings",
            "special_chars",
            "large_array",
            "nested_null",
        ])

        for prop_name, prop_schema in properties.items():
            if prop_name in required:
                arguments[prop_name] = self._apply_edge_strategy(prop_schema, edge_type)
            else:
                # Edge case: omit optional
                if edge_type == "missing_optional" and random.random() < 0.7:
                    continue
                arguments[prop_name] = self._apply_edge_strategy(prop_schema, edge_type)

        return arguments

    def _apply_edge_strategy(self, schema: dict[str, Any], edge_type: str) -> Any:
        """Apply an edge case transformation to a value."""
        if edge_type == "all_null":
            return None
        elif edge_type == "empty_strings" and schema.get("type") == "string":
            return ""
        elif edge_type == "boundary_numbers" and schema.get("type") in ("number", "integer"):
            min_val = schema.get("minimum", -1000)
            max_val = schema.get("maximum", 1000)
            return min_val if random.random() < 0.5 else max_val
        elif edge_type == "special_chars" and schema.get("type") == "string":
            specials = ["<script>alert('xss')</script>", "'\"\\\n\t", "🎉🚀💥", "中文arabic"]
            return random.choice(specials)
        elif edge_type == "large_array" and schema.get("type") == "array":
            return [self._generate_value(schema.get("items", {})) for _ in range(100)]
        else:
            return self._generate_value(schema)

    def _pick_edge_type(self, properties: dict[str, Any]) -> str:
        """Pick an edge case type based on property types."""
        return random.choice([
            "missing_optional",
            "all_null",
            "boundary_numbers",
            "empty_strings",
            "special_chars",
        ])

    def _generate_value(self, schema: dict[str, Any]) -> Any:
        """Generate a value from a JSON Schema."""
        schema_type = schema.get("type", "string")

        # Handle multiple types
        if isinstance(schema_type, list):
            schema_type = random.choice(schema_type)

        generator = self.GENERATORS.get(schema_type, self._gen_string)
        return generator(schema, self.config)

    def _gen_string(self, schema: dict[str, Any], cfg: SampleConfig) -> str:
        """Generate a string value."""
        enum = schema.get("enum")
        if enum:
            return random.choice(enum)

        examples = schema.get("examples", [])
        if examples:
            return random.choice(examples)

        # Generate pattern-based or generic strings
        patterns = [
            "sample_value",
            "test string with spaces",
            "test@example.com",
            "https://example.com/path",
            "2024-01-15T10:30:00Z",
            "ABC123def456",
        ]
        return random.choice(patterns)

    def _gen_integer(self, schema: dict[str, Any], cfg: SampleConfig) -> int:
        """Generate an integer value."""
        enum = schema.get("enum")
        if enum:
            return random.choice(enum)

        minimum = schema.get("minimum", 0)
        maximum = schema.get("maximum", 100)
        return random.randint(minimum, maximum)

    def _gen_number(self, schema: dict[str, Any], cfg: SampleConfig) -> float:
        """Generate a number value."""
        enum = schema.get("enum")
        if enum:
            return random.choice(enum)

        minimum = schema.get("minimum", 0.0)
        maximum = schema.get("maximum", 1.0)
        return random.uniform(minimum, maximum)

    def _gen_boolean(self, schema: dict[str, Any], cfg: SampleConfig) -> bool:
        """Generate a boolean value."""
        enum = schema.get("enum")
        if enum:
            return random.choice(enum)
        return random.choice([True, False])

    def _gen_array(self, schema: dict[str, Any], cfg: SampleConfig) -> list[Any]:
        """Generate an array value."""
        min_items = schema.get("minItems", 0)
        max_items = schema.get("maxItems", 5)
        item_count = random.randint(min_items, max_items)
        items = [self._generate_value(schema.get("items", {})) for _ in range(item_count)]
        return items

    def _gen_object(self, schema: dict[str, Any], cfg: SampleConfig) -> dict[str, Any]:
        """Generate an object value."""
        properties = schema.get("properties", {})
        required = set(schema.get("required", []))

        obj: dict[str, Any] = {}
        for prop_name, prop_schema in properties.items():
            if prop_name in required or random.random() < 0.7:
                obj[prop_name] = self._generate_value(prop_schema)

        return obj

    def save_samples(self, samples: list[GeneratedSample], tool_spec: dict[str, Any] | None = None) -> Path:
        """
        Save generated samples to the output directory.

        Args:
            samples: Generated samples to save
            tool_spec: Optional ToolSpec to save alongside samples

        Returns:
            Path to the output directory
        """
        if self.config.output_dir is None:
            output_dir = Path("samples")
        else:
            output_dir = self.config.output_dir

        output_dir.mkdir(parents=True, exist_ok=True)

        # Save the spec if provided
        if tool_spec:
            spec_path = output_dir / "spec.json"
            spec_path.write_text(json.dumps(tool_spec, indent=2))

        manifest_path = output_dir / "manifest.json"

        manifest: list[dict[str, Any]] = []
        for sample in samples:
            sample_path = output_dir / f"{sample.sample_id}.json"
            sample_data = {
                "tool_name": sample.tool_name,
                "arguments": sample.arguments,
                "sample_id": sample.sample_id,
                "is_edge_case": sample.is_edge_case,
                "edge_case_type": sample.edge_case_type,
                "generated_at": sample.generated_at,
            }
            sample_path.write_text(json.dumps(sample_data, indent=2))
            manifest.append({
                "sample_id": sample.sample_id,
                "file": f"{sample.sample_id}.json",
                "is_edge_case": sample.is_edge_case,
                "edge_case_type": sample.edge_case_type,
            })

        manifest_path.write_text(json.dumps(manifest, indent=2))
        return output_dir
