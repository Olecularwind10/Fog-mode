"""Build a clean, self-contained Lambda source bundle in dist_lambda/."""

from pathlib import Path
import shutil


BACKEND_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BACKEND_DIR / "dist_lambda"
ROOT_FILES = ("engine.py", "seed_data.py", "aws_helpers.py")
PACKAGE_DIRS = ("handlers", "adapters")


def _copy_python_tree(source: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    for path in sorted(source.rglob("*")):
        relative = path.relative_to(source)
        if "tests" in relative.parts or "__pycache__" in relative.parts or path.suffix == ".pyc":
            continue
        if path.is_dir():
            continue
        if path.suffix != ".py":
            continue
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)


def prepare_bundle() -> Path:
    if OUTPUT_DIR.exists():
        shutil.rmtree(OUTPUT_DIR)
    OUTPUT_DIR.mkdir(parents=True)

    for name in ROOT_FILES:
        source = BACKEND_DIR / name
        if source.is_file():
            shutil.copy2(source, OUTPUT_DIR / name)

    for name in PACKAGE_DIRS:
        source = BACKEND_DIR / name
        if source.is_dir():
            _copy_python_tree(source, OUTPUT_DIR / name)

    return OUTPUT_DIR


if __name__ == "__main__":
    print(prepare_bundle())
