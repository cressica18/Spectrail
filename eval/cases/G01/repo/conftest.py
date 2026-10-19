import sys
from pathlib import Path

# Ensure the app package/module is importable within tests
sys.path.insert(0, str(Path(__file__).resolve().parent))
