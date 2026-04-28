"""
Shared pytest configuration.

Without tests/__init__.py, pytest's default 'prepend' import mode walks up
from the test files and stops at tests/ (the first directory without
__init__.py), inserting the repository root (the parent of tests/) into
sys.path[0].

This means 'from core.utils import ...' resolves to this repo's core/utils.py
instead of some unrelated parent-directory module.

This conftest provides a belt-and-suspenders backup insertion in case pytest
is invoked from an unexpected working directory.
"""

import sys
from pathlib import Path

# Repository root — the package root for all our source modules
_ROOT_STR = str(Path(__file__).parent.parent.resolve())

if _ROOT_STR not in sys.path:
    sys.path.insert(0, _ROOT_STR)
