"""Render 1080x1350 Instagram carousel slides via Windows System.Drawing."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="Render 1080x1350 carousel slides.")
    parser.add_argument("spec", type=Path, help="Path to carousel JSON spec")
    parser.add_argument("out_dir", type=Path, help="Output directory for slide PNGs")
    args = parser.parse_args()

    ps_script = Path(__file__).resolve().with_name("render_slides.ps1")
    cmd = [
        "powershell",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(ps_script),
        "-SpecPath",
        str(args.spec.resolve()),
        "-OutDir",
        str(args.out_dir.resolve()),
    ]
    res = subprocess.run(cmd, check=False, capture_output=True, text=True)
    if res.stdout:
        print(res.stdout.strip())
    if res.returncode != 0:
        print(res.stderr.strip(), file=sys.stderr)
        return res.returncode
    return 0


if __name__ == "__main__":
    sys.exit(main())
