"""Do the arguments fit what the tool declares? Nothing else in the gate looks at unknown ones."""

from __future__ import annotations

from jsonschema import Draft202012Validator


def problem(schema: dict, args: dict) -> str | None:
    """None, or what is wrong, written for the agent so that it can correct itself.

    JSON Schema allows undeclared parameters unless a tool forbids them. The gate turns that around:
    no rule knows what `force=true` would do, so it is refused unless the tool allows extras.
    """
    if "additionalProperties" not in schema:
        extra = sorted(set(args) - set(schema.get("properties", {})))
        if extra:
            return f"This tool has no parameter called {', '.join(extra)}."
    error = next(Draft202012Validator(schema).iter_errors(args), None)
    if error is None:
        return None
    place = ".".join(str(step) for step in error.absolute_path)
    return f"{place + ': ' if place else ''}{error.message[:200]}"
