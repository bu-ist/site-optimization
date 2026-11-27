"""Loads the optional PDF libraries the advanced scripts use, or stops with one sentence that
names what is missing. The libraries are not part of Python, and nothing here installs them:
references/advanced-audit.md describes the virtual environment that holds them."""
import importlib
import os
import sys

if sys.version_info < (3, 9):
    sys.exit("This needs Python 3.9 or newer; this is Python %d.%d. Install a current Python from "
             "https://www.python.org/downloads/ and try again." % sys.version_info[:2])

# Module name on the left, the name pip installs it under on the right.
PACKAGES = {"pikepdf": "pikepdf", "fitz": "pymupdf", "pdfplumber": "pdfplumber>=0.10"}


def require(*modules):
    """The imported modules, in the order asked for. Exits when any is missing."""
    loaded, missing = [], []
    for name in modules:
        try:
            loaded.append(importlib.import_module(name))
        except ImportError:
            missing.append(PACKAGES.get(name, name))
    if missing:
        script = os.path.basename(sys.argv[0]) or "This script"
        sys.exit("%s needs the Python package%s %s, which %s not installed: make a virtual environment with "
                 "\"python3 -m venv\", use its pip to install %s there, and run this script with its python "
                 "(references/advanced-audit.md has the commands)."
                 % (script, "" if len(missing) == 1 else "s", " and ".join(missing),
                    "is" if len(missing) == 1 else "are", "it" if len(missing) == 1 else "them"))
    return loaded[0] if len(loaded) == 1 else loaded
