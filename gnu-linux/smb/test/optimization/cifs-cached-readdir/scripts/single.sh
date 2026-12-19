#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
# Generate the extra plan separately, without replacing the main plans.
d=$(cd "$(dirname "$0")/.." && pwd)
s=$1
cmp "$d/scripts/run.sh" "$s/run.sh"
sed 's/\[\[ $group == ls || $group == direct \]\]/[[ $group == single ]]/' "$s/run.sh" > "$s/one.sh"
PYTHONPATH="$d/scripts" python3 -B - <<'PY' > "$s/single.plan"
from plan import plan
for row in plan("single"):
    print(*row)
PY
(cd "$s"; sha256sum single.plan one.sh scan interleave trace.sh)
