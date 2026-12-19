#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Run next to compare.sh. Zero rounds sets up only the common guest and trace helpers.
source ./compare.sh "$1" "$2" 0
if [[ $role == server ]]; then
    fixture=$(mktemp /tmp/s_test/compound.XXXXXXXX)
    trap 'rc=$?; rm -f -- "$fixture"; cleanup "$rc"' EXIT
    python3 - "$fixture" <<'PY'
import sys
with open(sys.argv[1], "wb") as f:
    f.write(bytes(range(251))*40)
PY
    basename "$fixture" > "$l/name"
fi
for tag in base inline-aux decrypt-in-place dequeue-wake; do
    key=$tag
    echo "$(date -Is) $key"
    if [[ $role == server ]]; then
        load_module
        trace_server
    else
        await_peer tracing
        name=$(cat "$l/name")
        [[ $name =~ ^compound\.[[:alnum:]]+$ ]]
        for mode in plain seal; do
            timeout 30s ./compound "$server" "$name" "$mode"
        done
        mark verified
        await_peer untraced
    fi
    echo "$key ok"
done
