#!/usr/bin/env bash
# Run every check on the repository: the text lint, a compile of every Python file, and each
# test-*.sh. Prints one line per test and exits 1 if any failed.
#
#   bash tests/run-tests.sh            everything
#   SKIP_BROWSER=1 bash tests/run-tests.sh   skip tests that need Chrome, Edge or Chromium
#   PYTHON=/usr/bin/python3 bash tests/run-tests.sh   choose the Python (3.9 or newer)
set -uo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$DIR/.." && pwd)"
export PYTHON="${PYTHON:-python3}"
export PYTHONDONTWRITEBYTECODE=1
failed=()

echo "Python: $("$PYTHON" --version 2>&1)"

echo "lint"
"$PYTHON" "$DIR/lint.py" || failed+=("lint")

echo "compile"
if "$PYTHON" - "$ROOT" <<'PY'
import os, sys
bad = 0
for base, dirs, names in os.walk(sys.argv[1]):
    dirs[:] = [d for d in dirs if d not in (".git", "third-party", "__pycache__")]
    for n in names:
        if n.endswith(".py"):
            path = os.path.join(base, n)
            try:
                compile(open(path, encoding="utf-8").read(), path, "exec")
            except SyntaxError as e:
                print("  %s: %s" % (os.path.relpath(path, sys.argv[1]), e))
                bad = 1
sys.exit(bad)
PY
then echo "  ok"; else failed+=("compile"); fi

for t in "$DIR"/test-*.sh; do
  name="$(basename "$t" .sh)"
  echo "$name"
  bash "$t" || failed+=("$name")
done

echo
if [ "${#failed[@]}" -eq 0 ]; then echo "All tests passed."; exit 0; fi
echo "Failed: ${failed[*]}"
exit 1
