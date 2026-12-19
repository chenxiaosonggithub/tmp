#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
# Generate the extra plan separately, without replacing the main plans.
d=$(cd "$(dirname "$0")/.." && pwd)
s=$1
cmp "$d/scripts/run.sh" "$s/run.sh"
sed 's/\[\[ $group == ls || $group == direct \]\]/[[ $group == confirm ]]/' "$s/run.sh" > "$s/repeat.sh"
PYTHONPATH="$d/scripts" python3 -B - <<'PY' > "$s/confirm.plan"
from plan import plan
for row in plan("confirm"):
    print(*row)
PY
(cd "$s"; sha256sum confirm.plan repeat.sh scan interleave trace.sh)
