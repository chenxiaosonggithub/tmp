# SPDX-License-Identifier: GPL-2.0-only
# At each WAIT, press Enter only after the other console shows the matching DONE.
signal_step() {
    printf 'DONE %s\n' "$1"
}
await_step() {
    printf 'WAIT %s\n' "$1"
    read -r -t 120
    [[ -z $REPLY ]]
}
