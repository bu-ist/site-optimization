#!/usr/bin/env python3
"""Check one PDF or rank several: what stands between each and a screen reader user, and which
route fixes it. Standard library only. Run with --help for the options."""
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

from sclib import pdf  # noqa: E402

if __name__ == "__main__":
    sys.exit(pdf.main())
