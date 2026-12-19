#!/bin/bash
# State of watched cases, printed and written to watch_check_<date>_<time>.log. Reads only.
#   cd <folder of cases> && bash watch_check.sh [case ...]     (default: every case)

log="watch_check_$(date +%Y%m%d_%H%M).log"
cases=("$@")
[ ${#cases[@]} -gt 0 ] || for f in */simflow.config; do [ -f "$f" ] && cases+=("${f%/*}"); done

jobs=$(squeue -h -u "$USER" -o '%i|%j|%T|%M|%L|%E|%Z' 2>&1)

report() {
    echo "watch check  $(date '+%F %T')  $PWD"
    lfs quota -h -u "$USER" . 2>/dev/null | tail -2
    for c in "${cases[@]}"; do
        c=${c%/}
        [ -f "$c/simflow.config" ] || { echo; echo "== $c: no simflow.config"; continue; }
        problem=$(grep -oP '^\s*problem\s*=\s*"?\K[^"#\s]+' "$c/simflow.config" | head -1)
        run=$(grep -oP '^\s*dir\s*=\s*"?\K[^"#\s]+' "$c/simflow.config" | head -1)
        echo
        echo "================ $c"
        echo "script : $(grep -hE '^WATCH(_DELETE)?=' "$c/mainFlex.sh" 2>/dev/null | tr '\n' ' ' | grep . || echo 'no watcher in mainFlex.sh')"
        echo "jobs   : (id name state run left dependency)"
        echo "$jobs" | awk -F'|' -v d="$(cd "$c" && pwd -P)" '$7 == d { print "    " $1, $2, $3, $4, $5, $6 }'
        echo "config : $(grep -E '^\s*restart(TsId|Flag)' "$c/simflow.config" | tr -s ' \n' ' ')"
        othd="$c/$run/$problem.othd"
        [ -f "$othd" ] || othd=$(ls -v "$c"/othd_files/archive/*.othd 2>/dev/null | tail -1)
        echo "step   : $(grep '^tsId ' "$othd" 2>/dev/null | tail -1 | awk '{print $2}')  (from ${othd#"$c"/})"
        echo "archive: $(ls "$c/othd_files/archive" 2>/dev/null | tr '\n' ' ')"
        echo "rst    : $(ls "$c/$run" 2>/dev/null | sed -n "s/^$problem\.\([0-9]*\)_[0-9]*\.rst$/\1/p" \
            | sort -n | uniq -c | awk '{ printf "%s(%s parts) ", $2, $1 }')"
        echo "out    : steps $(ls "$c/$run" 2>/dev/null | sed -n "s/^$problem\.\([0-9]*\)_[0-9]*\.out$/\1/p" \
            | sort -n | uniq | tr '\n' ' ')"
        echo "chain  :"
        grep -E "follow-on|Follow-on|not run" "$c/.casestatus.md" 2>/dev/null | tail -4 | sed 's/^/    /'
        echo "watcher:"
        grep -E "^[0-9]{4}-|deleted [0-9]|post job [0-9]+ submitted|step\(s\) failed|✗ [a-z]+:|Error|Traceback" \
            "$c/watch.log" 2>/dev/null | tail -14 | sed 's/^/    /'
    done
}

report 2>&1 | tee "$log"
echo
echo "written to $PWD/$log"
