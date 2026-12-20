"""Refresh the Lambda bundle used by the map and replay API contracts."""
from pathlib import Path
import json
import shutil

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "backend" / "dist_lambda" / "p1"


def main():
    package = TARGET / "core"
    package.mkdir(parents=True, exist_ok=True)
    (TARGET / "__init__.py").write_text("", encoding="utf-8")
    for source in (ROOT / "core").glob("*.py"):
        text = source.read_text(encoding="utf-8").replace("from core.", "from .")
        (package / source.name).write_text(text, encoding="utf-8")
    data = TARGET / "data"
    data.mkdir(parents=True, exist_ok=True)
    for name in ("stations.json", "demo_station_graphs.json", "trains_seed.json"):
        shutil.copyfile(ROOT / "data" / name, data / name)
    scenarios = data / "scenarios"
    scenarios.mkdir(exist_ok=True)
    for source in (ROOT / "data" / "scenarios").glob("*.json"):
        shutil.copyfile(source, scenarios / source.name)
    print(f"Updated {TARGET}")


if __name__ == "__main__":
    main()
