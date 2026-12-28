import runpy
import sys
from pathlib import Path


if __name__ == "__main__":
    app_directory = Path(__file__).resolve().parent / "basic_python"
    sys.path.insert(0, str(app_directory))
    runpy.run_path(str(app_directory / "main.py"), run_name="__main__")
