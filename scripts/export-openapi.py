import json
import sys
from pathlib import Path

repository_root = Path(__file__).resolve().parents[1]
backend_root = repository_root / "backend"
sys.path.insert(0, str(backend_root))

from app.main import app  # noqa: E402

output_path = repository_root / "contracts" / "openapi" / "openapi.json"
output_path.parent.mkdir(parents=True, exist_ok=True)
output_path.write_text(
    json.dumps(app.openapi(), indent=2, ensure_ascii=False) + "\n",
    encoding="utf-8",
)
print(f"Exported {output_path.relative_to(repository_root)}")
