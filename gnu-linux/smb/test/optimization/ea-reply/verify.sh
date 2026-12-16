#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run in results/ after both versions. Verify artifact identity and comparability.
set -euo pipefail
export LC_ALL=C
expected=(12a89e85663c9d8cc4d2a6ec3269ee0c5e9ae2ce b085690dd752bbbaaa2356d8033bd27f102d2783)
i=0
for v in target parent; do
    b=$v-build.log c=$v-bench.log s=$v-verify.log
    [[ $(head -1 "$b") == "${expected[i++]}" ]]
    grep -Fxq 'build_rc=0' "$b"
    grep -q '^Kernel: .*bzImage is ready' "$b"
    grep -q 'DEPMOD ' "$b"
    if grep -Ei 'fail!|error:|\*\*\*' "$b"; then exit 1; fi
    grep -Fxq 'complete bench' "$c"
    [[ $(grep -c '^unmounted ' "$c") == 2 && $(grep -c '^//' "$c") == 2 ]]
    [[ $(head -1 "$c") == "$(sed -n '3p' "$s")" ]]
    [[ $(grep '/sys/kernel/notes$' "$c") == "$(grep '/sys/kernel/notes$' "$s")" ]]
    notes=$(awk '$2=="vmlinux.notes" {print $1}' "$b")
    [[ ${#notes} == 64 ]]
    grep -Fqx "$notes  /sys/kernel/notes" "$s"
    for module in cifs ksmbd; do
        log=$c count=2
        if [[ $module == ksmbd ]]; then log=$s count=1; fi
        id=$(awk -v suffix="/$module.ko" '$1 ~ "^x86_64-build/fs/" && index($1,suffix) {getline; print $3}' "$b")
        digest=$(awk -v suffix="/$module.ko" 'length($1)==64 && index($2,suffix) {print $1}' "$b")
        [[ ${#id} == 40 && ${#digest} == 64 ]]
        [[ $(grep -Fxc "$module ID $id" "$log") == "$count" ]]
        grep -Eq "^$digest  .*/$module\\.ko$" "$log"
        echo "$v $module ID $id"
    done
    awk '/^sample /{n++; if ($4!=0) m++; q+=$7; c+=$8; d+=$10}
         END{if(n!=24 || m!=20) exit 1
             print n,"samples including warmups. QUERY_INFO",q,"CREATE",c,"QUERY_DIRECTORY",d}' "$c"
    grep -Fxq 'complete control' "$v-control.log"
    diff -u <(grep '^//' "$c") <(grep '^//' "$v-control.log")
    diff -u <(grep '^//' "$c") <(grep '^//' "$v-trace-client.log")
    for window in "$v" "$v-ctrl"; do
        awk -v w="$window" '
          /^(SMB2_QUERY_INFO|SMB2_QUERY_DIRECTORY|warning|error|other|clients|open_files):/ {
              if (NR==FNR) a[$1]=$2; else a[$1]=$2-a[$1]
              if (($1=="clients:" || $1=="open_files:") && $2!=0) bad=1
          }
          END {if (bad || length(a)!=7) exit 1
               print w, "QUERY_INFO", a["SMB2_QUERY_INFO:"], "QUERY_DIRECTORY", a["SMB2_QUERY_DIRECTORY:"],
                   "warning", a["warning:"], "error", a["error:"], "other", a["other:"]}' \
            "$window.before" "$window.after"
    done
done

# Compare all workload counters by run, excluding only the elapsed time.
diff -u <(grep '^sample ' target-bench.log | cut -d' ' -f1-5,7-) \
        <(grep '^sample ' parent-bench.log | cut -d' ' -f1-5,7-)
# Compare the full mount options, timing tools, scripts, kernel and data.
diff -u <(grep -E '  .*/(\.config|bzImage|cifs\.ko)$' target-build.log) \
        <(grep -E '  .*/(\.config|bzImage|cifs\.ko)$' parent-build.log)
diff -u <(sed -n '2d;1,10p;/^\/\//p' target-bench.log) \
        <(sed -n '2d;1,10p;/^\/\//p' parent-bench.log)
diff -u <(sed '4d;/ksmbd\.ko$/d;/^ksmbd ID /d' target-verify.log) \
        <(sed '4d;/ksmbd\.ko$/d;/^ksmbd ID /d' parent-verify.log)
[[ $(sed -n '2p' target-bench.log) != "$(sed -n '2p' parent-bench.log)" ]]
[[ $(sed -n '4p' target-verify.log) != "$(sed -n '4p' parent-verify.log)" ]]
[[ $(grep '^ksmbd ID ' target-verify.log) != "$(grep '^ksmbd ID ' parent-verify.log)" ]]
echo "Build, loaded modules, reboots, mounts, configuration and data verified."
