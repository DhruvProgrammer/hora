import argparse
import csv
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class ValidationError:
    location: str
    field: str
    message: str

    def format(self) -> str:
        return f"[{self.location}] {self.field}: {self.message}"


SUPPORTED_TYPES = {"str", "int", "float", "bool", "list", "dict"}


def load_schema(schema_path: Path) -> dict[str, Any]:
    if not schema_path.exists():
        raise ValueError(f"Schema file not found: {schema_path}")
    try:
        raw = json.loads(schema_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in schema ({schema_path}): {exc}") from exc

    if not isinstance(raw, dict) or not isinstance(raw.get("fields"), dict):
        raise ValueError("Schema must be a JSON object containing a 'fields' mapping.")

    for field_name, rule in raw["fields"].items():
        if not isinstance(rule, dict):
            raise ValueError(f"Rule for field '{field_name}' must be an object.")
        field_type = rule.get("type")
        if field_type not in SUPPORTED_TYPES:
            raise ValueError(
                f"Unsupported type '{field_type}' for field '{field_name}'. "
                f"Allowed: {sorted(SUPPORTED_TYPES)}"
            )
    return raw


def _coerce_csv_value(value: str, expected_type: str) -> tuple[Any, str | None]:
    trimmed = value.strip()
    if expected_type == "str":
        return value, None
    if trimmed == "":
        return None, "empty value"
    if expected_type == "int":
        try:
            if "." in trimmed:
                return None, f"expected int, got '{value}'"
            return int(trimmed), None
        except ValueError:
            return None, f"expected int, got '{value}'"
    if expected_type == "float":
        try:
            return float(trimmed), None
        except ValueError:
            return None, f"expected float, got '{value}'"
    if expected_type == "bool":
        lowered = trimmed.lower()
        if lowered in {"true", "1", "yes"}:
            return True, None
        if lowered in {"false", "0", "no"}:
            return False, None
        return None, f"expected bool (true/false), got '{value}'"
    if expected_type in {"list", "dict"}:
        try:
            parsed = json.loads(trimmed)
        except json.JSONDecodeError:
            return None, f"expected JSON {expected_type}, got '{value}'"
        if expected_type == "list" and isinstance(parsed, list):
            return parsed, None
        if expected_type == "dict" and isinstance(parsed, dict):
            return parsed, None
        return None, f"expected JSON {expected_type}, got '{value}'"
    return None, f"unsupported type '{expected_type}'"


def _check_value_type(value: Any, expected_type: str) -> bool:
    if expected_type == "bool":
        return isinstance(value, bool)
    if expected_type == "int":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected_type == "float":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected_type == "str":
        return isinstance(value, str)
    if expected_type == "list":
        return isinstance(value, list)
    if expected_type == "dict":
        return isinstance(value, dict)
    return False


def validate_record(
    record: dict[str, Any],
    fields_spec: dict[str, dict[str, Any]],
    location: str,
    strict_unknown: bool = True,
) -> list[ValidationError]:
    errors: list[ValidationError] = []

    if strict_unknown:
        for key in record:
            if key not in fields_spec:
                errors.append(
                    ValidationError(location=location, field=str(key), message="unexpected field")
                )

    for field_name, rule in fields_spec.items():
        expected_type = rule["type"]
        required = bool(rule.get("required", False))
        nullable = bool(rule.get("nullable", False))

        if field_name not in record:
            if required:
                errors.append(
                    ValidationError(location=location, field=field_name, message="missing required field")
                )
            continue

        val = record[field_name]
        if val is None:
            if nullable:
                continue
            if required:
                errors.append(
                    ValidationError(location=location, field=field_name, message="field cannot be null")
                )
            continue

        if not _check_value_type(val, expected_type):
            errors.append(
                ValidationError(
                    location=location,
                    field=field_name,
                    message=f"expected {expected_type}, got {type(val).__name__}",
                )
            )
            continue

        if expected_type == "str":
            min_len = rule.get("min_length")
            if isinstance(min_len, int) and len(val) < min_len:
                errors.append(
                    ValidationError(
                        location=location,
                        field=field_name,
                        message=f"length {len(val)} is less than min_length {min_len}",
                    )
                )

        if expected_type in {"int", "float"}:
            min_val = rule.get("min")
            max_val = rule.get("max")
            if min_val is not None and val < min_val:
                errors.append(
                    ValidationError(
                        location=location,
                        field=field_name,
                        message=f"value {val} is less than min {min_val}",
                    )
                )
            if max_val is not None and val > max_val:
                errors.append(
                    ValidationError(
                        location=location,
                        field=field_name,
                        message=f"value {val} exceeds max {max_val}",
                    )
                )

        allowed = rule.get("enum")
        if isinstance(allowed, list) and val not in allowed:
            errors.append(
                ValidationError(
                    location=location,
                    field=field_name,
                    message=f"value {val!r} not in allowed set {allowed!r}",
                )
            )

    return errors


def validate_json_file(data_path: Path, schema: dict[str, Any], strict_unknown: bool) -> list[ValidationError]:
    if not data_path.exists():
        raise ValueError(f"Data file not found: {data_path}")
    try:
        payload = json.loads(data_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Malformed JSON in {data_path}: {exc}") from exc

    fields_spec = schema["fields"]
    if isinstance(payload, dict):
        return validate_record(payload, fields_spec, "root", strict_unknown=strict_unknown)
    if isinstance(payload, list):
        errors: list[ValidationError] = []
        for idx, item in enumerate(payload):
            if not isinstance(item, dict):
                errors.append(
                    ValidationError(
                        location=f"item[{idx}]",
                        field="<record>",
                        message=f"expected object, got {type(item).__name__}",
                    )
                )
                continue
            errors.extend(
                validate_record(item, fields_spec, f"item[{idx}]", strict_unknown=strict_unknown)
            )
        return errors

    raise ValueError(f"JSON top-level value in {data_path} must be an object or array of objects.")


def validate_csv_file(data_path: Path, schema: dict[str, Any], strict_unknown: bool) -> list[ValidationError]:
    if not data_path.exists():
        raise ValueError(f"Data file not found: {data_path}")

    fields_spec = schema["fields"]
    errors: list[ValidationError] = []

    try:
        with data_path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames is None:
                raise ValueError(f"CSV file has no header row: {data_path}")

            headers = [h for h in reader.fieldnames if h is not None]
            if strict_unknown:
                for col in headers:
                    if col not in fields_spec:
                        errors.append(
                            ValidationError(
                                location="header",
                                field=col,
                                message="unexpected column",
                            )
                        )

            for row_num, row in enumerate(reader, start=2):
                coerced: dict[str, Any] = {}
                for key, raw_val in row.items():
                    if key is None:
                        errors.append(
                            ValidationError(
                                location=f"row {row_num}",
                                field="<extra>",
                                message=f"extra unheaded values: {raw_val!r}",
                            )
                        )
                        continue
                    if raw_val is None:
                        coerced[key] = None
                        continue
                    if key in fields_spec:
                        expected_type = fields_spec[key]["type"]
                        nullable = bool(fields_spec[key].get("nullable", False))
                        if raw_val.strip() == "" and nullable:
                            coerced[key] = None
                        else:
                            parsed_val, err = _coerce_csv_value(raw_val, expected_type)
                            if err is not None:
                                errors.append(
                                    ValidationError(
                                        location=f"row {row_num}",
                                        field=key,
                                        message=err,
                                    )
                                )
                            else:
                                coerced[key] = parsed_val
                    elif strict_unknown:
                        errors.append(
                            ValidationError(
                                location=f"row {row_num}",
                                field=key,
                                message="unexpected field",
                            )
                        )

                errors.extend(
                    validate_record(
                        coerced,
                        fields_spec,
                        f"row {row_num}",
                        strict_unknown=False,
                    )
                )
    except csv.Error as exc:
        raise ValueError(f"Malformed CSV in {data_path}: {exc}") from exc

    return errors


def run_cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="data_guard",
        description="Validate JSON or CSV data against a schema with clear diagnostics.",
    )
    parser.add_argument("data_file", type=Path, help="Path to input .json or .csv file")
    parser.add_argument("--schema", required=True, type=Path, help="Path to schema JSON file")
    parser.add_argument(
        "--allow-extra",
        action="store_true",
        help="Allow unknown fields/columns not declared in schema",
    )

    args = parser.parse_args(argv)
    strict_unknown = not args.allow_extra

    try:
        schema = load_schema(args.schema)
        suffix = args.data_file.suffix.lower()
        if suffix == ".json":
            errors = validate_json_file(args.data_file, schema, strict_unknown=strict_unknown)
        elif suffix == ".csv":
            errors = validate_csv_file(args.data_file, schema, strict_unknown=strict_unknown)
        else:
            raise ValueError(f"Unsupported data file extension '{suffix}'. Use .json or .csv.")
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    if errors:
        for err in errors:
            print(err.format(), file=sys.stderr)
        print(f"Validation failed with {len(errors)} issue(s).", file=sys.stderr)
        return 1

    print(f"OK: '{args.data_file}' passed schema validation.")
    return 0


if __name__ == "__main__":
    sys.exit(run_cli())
