#!/usr/bin/env python3
"""Convenience wrapper to run the IL2CPP dumper."""
import sys
from pathlib import Path

# Ensure the package is importable
skill_scripts = Path(__file__).parent
sys.path.insert(0, str(skill_scripts))

from il2cpp_dumper_py.cli import main

if __name__ == "__main__":
    main()
