
# cifs: use small request buffers for short SMB2 QUERY_INFO

```sh
mount -t cifs //192.168.53.210/test /mnt \
    -o username=root,vers=3.1.1,nounix,actimeo=0,nohandlecache

src=~
statbin=$(command -v gnustat || command -v stat)

(
    set -e
    export LC_ALL=C

    d=$(mktemp -d /mnt/query.XXXXXX)
    cd "$d"

    # 准备测试数据
    printf hello > f
    rsync -a "$src/fs/" fs/
    rsync -a fs/ "$src/copy/"
    sleep 2

    # 测试 stat、statfs、rsync
    hyperfine --shell=none --warmup 1 --runs 5 \
        --export-json "$src/time.json" \
        -n stat "$statbin --cached=never -c %s -- $(printf 'f %.0s' {1..10000})" \
        -n statfs "$statbin -f -c %a -- $(printf '. %.0s' {1..10000})" \
        -n rsync "rsync -a $src/copy/ fs/"

    jq '.results[] | {command, median, mean}' "$src/time.json"

    cd /
    rm -r "$d"
)


{
  "command": "stat",
  "median": 7.962512081,
  "mean": 7.896035728799999
}
{
  "command": "statfs",
  "median": 10.284318868,
  "mean": 10.0545998152
}
{
  "command": "rsync",
  "median": 2.066101132,
  "mean": 2.0621616784
}

{
  "command": "stat",
  "median": 7.7988349800000005,
  "mean": 7.802405854600001
}
{
  "command": "statfs",
  "median": 10.185361508,
  "mean": 10.1316994112
}
{
  "command": "rsync",
  "median": 2.050203862,
  "mean": 2.0393436662
}
```
