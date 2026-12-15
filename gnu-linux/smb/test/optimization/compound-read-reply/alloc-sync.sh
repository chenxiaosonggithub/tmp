# SPDX-License-Identifier: GPL-2.0-only
# Sourced by both guests. Re-open the same NFS file (close-to-open consistency).
signal_file=$PWD/$v-alloc.signal
signal_step() {
    printf '%s\n' "$1" > "$signal_file"
}
await_step() {
    local i state
    for ((i=0; i<600; ++i)); do
        if read -r state < "$signal_file" && [[ $state == "$1" ]]; then return; fi
        sleep 0.1
    done
    echo "Timeout waiting for $1" >&2
    exit 1
}
