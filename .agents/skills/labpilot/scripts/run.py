"""Run the nearby LabPilot CLI from the researcher's working directory."""

import sys
from pathlib import Path

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    here = Path(__file__).resolve().parent
    # Prefer the portable copy. In a source checkout use the repository package.
    root = here if (here / "labpilot" / "cli.py").is_file() else here.parents[3]
    if not (root / "labpilot" / "cli.py").is_file():
        raise SystemExit("Missing LabPilot runtime. Reinstall the complete project skill.")
    sys.path.insert(0, str(root))
    from labpilot.cli import main

    raise SystemExit(main())
