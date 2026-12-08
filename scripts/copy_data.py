# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Zuhal Karadavut

"""Copy the benchmark result files that release-gate reads into data/.

Usage: python scripts/copy_data.py PATH_TO_SQL_UNDER_COMPRESSION

The files are copied byte for byte. Nothing is changed or computed here.
After copying, update the commit id in data/PROVENANCE.md by hand.
"""

import shutil
import sys
from pathlib import Path

VARIANTS = ("f16", "q8_0", "q5_k_m", "q4_k_m")
FOLDERS = ("results", "results-full-dev")


def copy_data(source: Path, target: Path) -> list[Path]:
    """Copy <folder>/<variant>.json for every folder and variant. Return the copied files."""
    copied = []
    for folder in FOLDERS:
        (target / folder).mkdir(parents=True, exist_ok=True)
        for variant in VARIANTS:
            origin = source / folder / f"{variant}.json"
            if not origin.is_file():
                raise FileNotFoundError(f"missing result file: {origin}")
            destination = target / folder / origin.name
            shutil.copyfile(origin, destination)
            copied.append(destination)
    return copied


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    source = Path(sys.argv[1])
    target = Path(__file__).resolve().parent.parent / "data"
    for path in copy_data(source, target):
        print(f"copied {path.relative_to(target.parent)}")


if __name__ == "__main__":
    main()
