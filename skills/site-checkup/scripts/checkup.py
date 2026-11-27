#!/usr/bin/env python3
"""Check a website's pages and write a ranked report. Run with --help for the commands."""
import os
import sys

if sys.version_info < (3, 9):
    sys.exit("This needs Python 3.9 or newer; this is Python %d.%d. Install a current Python from "
             "https://www.python.org/downloads/ and try again." % sys.version_info[:2])

HERE = os.path.dirname(os.path.abspath(__file__))
for lib in (os.path.join(HERE, "lib"), os.path.join(HERE, "..", "..", "..", "lib")):
    if os.path.isdir(os.path.join(lib, "sclib")):
        sys.path.insert(0, os.path.abspath(lib))
        break
else:
    sys.exit("The shared library folder (lib/sclib) is missing. Reinstall the site-optimization plugin.")

from sclib import checkup  # noqa: E402

if __name__ == "__main__":
    sys.exit(checkup.main())
