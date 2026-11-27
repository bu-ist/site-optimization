#!/usr/bin/env python3
"""Check one page, or a draft before it is published.

  page_check.py page ADDRESS-OR-FILE [--once] [--out FILE] [--profile NAME]
  page_check.py draft FILE [--title TEXT] [--lang CODE] [--out FILE] [--profile NAME]
  page_check.py draft -          the draft is read from standard input

Add --help after either command for all of its options.
"""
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

from sclib import checkup, content  # noqa: E402


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "page":
        return checkup.main(argv)
    if argv and argv[0] == "draft":
        return content.main(argv[1:])
    print(__doc__.strip())
    return 0 if argv and argv[0] in ("-h", "--help") else 2


if __name__ == "__main__":
    sys.exit(main())
