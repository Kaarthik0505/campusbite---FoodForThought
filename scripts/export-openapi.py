import argparse
import json
import sys
from pathlib import Path

repository_root = Path(__file__).resolve().parents[1]
backend_root = repository_root / "backend"
sys.path.insert(0, str(backend_root))

from app.main import app  # noqa: E402

output_path = repository_root / "contracts" / "openapi" / "openapi.json"


def _difference_paths(expected: object, actual: object, path: str = "$") -> list[str]:
    if type(expected) is not type(actual):
        return [path]
    if isinstance(expected, dict) and isinstance(actual, dict):
        paths: list[str] = []
        for key in sorted(expected.keys() | actual.keys()):
            if key not in expected or key not in actual:
                paths.append(f"{path}.{key}")
            else:
                paths.extend(_difference_paths(expected[key], actual[key], f"{path}.{key}"))
        return paths
    if isinstance(expected, list) and isinstance(actual, list):
        paths = []
        for index in range(max(len(expected), len(actual))):
            if index >= len(expected) or index >= len(actual):
                paths.append(f"{path}[{index}]")
            else:
                paths.extend(_difference_paths(expected[index], actual[index], f"{path}[{index}]"))
        return paths
    return [] if expected == actual else [path]


def main() -> int:
    parser = argparse.ArgumentParser(description="Export or check the application OpenAPI schema.")
    parser.add_argument(
        "--check",
        action="store_true",
        help="compare the checked-in OpenAPI file to app.openapi() without writing files",
    )
    args = parser.parse_args()
    schema = app.openapi()

    if args.check:
        if not output_path.is_file():
            print(f"OpenAPI specification not found: {output_path}", file=sys.stderr)
            return 1
        expected = json.loads(output_path.read_text(encoding="utf-8"))
        differences = _difference_paths(expected, schema)
        if differences:
            print(
                f"OpenAPI differs at {len(differences)} location(s):",
                file=sys.stderr,
            )
            for path in differences[:20]:
                print(f"  {path}", file=sys.stderr)
            if len(differences) > 20:
                print(f"  ... and {len(differences) - 20} more", file=sys.stderr)
            return 1
        print("Checked-in OpenAPI matches app.openapi().")
        return 0

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(schema, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"Exported {output_path.relative_to(repository_root)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
