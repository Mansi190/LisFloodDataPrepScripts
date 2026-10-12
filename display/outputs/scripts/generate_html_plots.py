"""Render outputs for the shared HTML reference; use --scope all for both."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "shared"))
from generate_html_plots import main

if __name__ == "__main__":
    main("outputs")
