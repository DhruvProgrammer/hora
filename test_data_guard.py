import json
import tempfile
import unittest
from pathlib import Path

from data_guard import load_schema, run_cli, validate_csv_file, validate_json_file


class TestDataGuard(unittest.TestCase):
    def test_valid_json_list_and_single_object(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            schema_path = tmp / "schema.json"
            schema_path.write_text(
                json.dumps({
                    "fields": {
                        "id": {"type": "int", "required": True, "min": 1},
                        "name": {"type": "str", "required": True, "min_length": 2},
                        "score": {"type": "float", "min": 0.0, "max": 100.0, "nullable": True},
                        "active": {"type": "bool", "required": True},
                        "tags": {"type": "list"},
                        "meta": {"type": "dict"},
                    }
                }),
                encoding="utf-8",
            )
            schema = load_schema(schema_path)

            data_list = tmp / "items.json"
            data_list.write_text(
                json.dumps([
                    {
                        "id": 10,
                        "name": "Ada",
                        "score": None,
                        "active": True,
                        "tags": ["ml"],
                        "meta": {"role": "lead"},
                    }
                ]),
                encoding="utf-8",
            )
            self.assertEqual(validate_json_file(data_list, schema, strict_unknown=True), [])

            single_obj = tmp / "single.json"
            single_obj.write_text(
                json.dumps({
                    "id": 1,
                    "name": "Bo",
                    "score": 88.5,
                    "active": False,
                    "tags": [],
                    "meta": {},
                }),
                encoding="utf-8",
            )
            self.assertEqual(validate_json_file(single_obj, schema, strict_unknown=True), [])

    def test_json_bool_is_not_treated_as_int_or_float(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            schema_path = tmp / "schema.json"
            schema_path.write_text(
                json.dumps({
                    "fields": {
                        "count": {"type": "int", "required": True},
                        "ratio": {"type": "float", "required": True},
                    }
                }),
                encoding="utf-8",
            )
            schema = load_schema(schema_path)
            bad_json = tmp / "bad.json"
            bad_json.write_text(json.dumps({"count": True, "ratio": False}), encoding="utf-8")
            errors = validate_json_file(bad_json, schema, strict_unknown=True)
            self.assertEqual(len(errors), 2)
            self.assertIn("expected int, got bool", errors[0].message)
            self.assertIn("expected float, got bool", errors[1].message)

    def test_csv_coercion_and_errors(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            schema_path = tmp / "schema.json"
            schema_path.write_text(
                json.dumps({
                    "fields": {
                        "id": {"type": "int", "required": True, "min": 1},
                        "active": {"type": "bool", "required": True},
                        "role": {"type": "str", "enum": ["admin", "user"]},
                    }
                }),
                encoding="utf-8",
            )
            schema = load_schema(schema_path)

            good_csv = tmp / "good.csv"
            good_csv.write_text(
                "id,active,role\n3,true,admin\n", encoding="utf-8", newline=""
            )
            self.assertEqual(validate_csv_file(good_csv, schema, strict_unknown=True), [])

            bad_csv = tmp / "bad.csv"
            bad_csv.write_text(
                "id,active,role\n3.5,maybe,guest\n", encoding="utf-8", newline=""
            )
            errors = validate_csv_file(bad_csv, schema, strict_unknown=True)
            self.assertEqual(len(errors), 5)
            self.assertEqual(errors[0].location, "row 2")
            self.assertEqual(errors[0].field, "id")

    def test_cli_exit_codes(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            schema_path = tmp / "schema.json"
            schema_path.write_text(
                json.dumps({"fields": {"id": {"type": "int", "required": True}}}),
                encoding="utf-8",
            )
            valid_data = tmp / "ok.json"
            valid_data.write_text(json.dumps({"id": 42}), encoding="utf-8")
            self.assertEqual(run_cli([str(valid_data), "--schema", str(schema_path)]), 0)

            invalid_data = tmp / "fail.json"
            invalid_data.write_text(json.dumps({"id": "bad"}), encoding="utf-8")
            self.assertEqual(run_cli([str(invalid_data), "--schema", str(schema_path)]), 1)

            self.assertEqual(
                run_cli([str(tmp / "missing.json"), "--schema", str(schema_path)]), 2
            )


if __name__ == "__main__":
    unittest.main()
