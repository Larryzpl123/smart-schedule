#!/usr/bin/env bash
# Run every test. One line per file, a summary at the end, exit 1 if anything
# failed -- so it can be the last thing you do before building push.zip.
#
#   ./run_tests.sh              all of them, one per CPU core at a time (2-8)
#   ./run_tests.sh -j1          one at a time (each test's own output, in order)
#   ./run_tests.sh sport sample just the files whose name contains these
#   ./run_tests.sh -v pdf       show the failing lines for what you selected
#
# Each test starts its own copy of the app on its own port, so they can run in
# parallel -- but only up to a point: they are real browsers.
#
# Speed (2026-12): the slowest files start first (timings from the last run,
# kept in .test_times), and a new file starts the moment any one finishes --
# it used to run batches of 4 and wait for each batch's slowest. Leftover
# test servers from an interrupted run are cleared first: one still holding a
# port meant the next run quietly tested stale code.

set -uo pipefail
cd "$(dirname "$0")"

CORES=$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 4)
JOBS=$(( CORES < 2 ? 2 : (CORES > 8 ? 8 : CORES) ))
VERBOSE=0
PATTERNS=()
while [ $# -gt 0 ]; do
  case "$1" in
    -j*) JOBS="${1#-j}"; [ -n "$JOBS" ] || { shift; JOBS="$1"; } ;;
    -v)  VERBOSE=1 ;;
    -h|--help) sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *)   PATTERNS+=("$1") ;;
  esac
  shift
done

FILES=()
for f in test_*.py; do
  if [ ${#PATTERNS[@]} -eq 0 ]; then
    FILES+=("$f")
  else
    for p in "${PATTERNS[@]}"; do
      case "$f" in *"$p"*) FILES+=("$f"); break ;; esac
    done
  fi
done

if [ ${#FILES[@]} -eq 0 ]; then
  echo "no test files matched: ${PATTERNS[*]}"; exit 1
fi

# a 10-minute cap per file -- with whichever timeout this machine has: macOS
# ships none ("brew install coreutils" adds gtimeout); without one, no cap
if command -v timeout >/dev/null 2>&1; then TO="timeout 600"
elif command -v gtimeout >/dev/null 2>&1; then TO="gtimeout 600"
else TO=""; fi
export TO

# leftover test servers (only ours: they are started as "import app; app.app.run(port=...")
pkill -f "import app; app.app.run(port=" 2>/dev/null || true

# longest first, by last run's times; files never timed go first
TIMES=".test_times"
if [ -f "$TIMES" ]; then
  SORTED=()
  while IFS= read -r f; do SORTED+=("$f"); done < <(
    for f in "${FILES[@]}"; do
      t=$(awk -v f="$f" '$1==f {print $2}' "$TIMES"); echo "${t:-9999} $f"
    done | sort -rn | awk '{print $2}')
  FILES=("${SORTED[@]}")
fi

OUT=$(mktemp -d)
trap 'rm -rf "$OUT"' EXIT
START=$(date +%s)

run_one() {
  local f="$1"
  local log="$OUT/$f.log"
  local t0 t1
  t0=$(date +%s)
  $TO python3 "$f" > "$log" 2>&1
  local rc=$?
  t1=$(date +%s)
  # every test file prints "ALL PASS", "ALL PASSED" or "<n> FAILED"
  local n
  n=$(grep -c "  PASS  " "$log")
  if [ $rc -eq 0 ]; then
    printf "  ok    %-26s %3s checks  %ss\n" "$f" "$n" "$((t1 - t0))"
  elif [ $rc -eq 124 ]; then
    printf "  TIME  %-26s timed out after 600s\n" "$f"
  else
    printf "  FAIL  %-26s %s\n" "$f" \
      "$(grep -c '  FAIL  ' "$log") failed of $((n + $(grep -c '  FAIL  ' "$log")))"
    grep "  FAIL  " "$log" | sed 's/^/          /'
  fi
  echo "$rc" > "$OUT/$f.rc"
  echo "$f $((t1 - t0))" > "$OUT/$f.time"
}
export -f run_one
export OUT

echo "running ${#FILES[@]} test files, $JOBS at a time"
echo
# a pool, not batches: the next file starts as soon as any one finishes
printf '%s\n' "${FILES[@]}" | xargs -P "$JOBS" -I{} bash -c 'run_one "$1"' _ {}

# remember this run's times for the next one's ordering (merge, keep the rest)
{ cat "$OUT"/*.time 2>/dev/null
  # "|| awk", not "-f && awk": with no times file yet, the && form makes the
  # group fail, pipefail fails the pipeline, and the mv below never ran
  [ ! -f "$TIMES" ] || awk 'NR==FNR {seen[$1]=1; next} !($1 in seen)' <(cat "$OUT"/*.time 2>/dev/null) "$TIMES"
} | sort > "$TIMES.new" && mv "$TIMES.new" "$TIMES"

FAILED=()
CHECKS=0
for f in "${FILES[@]}"; do
  CHECKS=$((CHECKS + $(grep -c "  PASS  " "$OUT/$f.log")))
  [ "$(cat "$OUT/$f.rc" 2>/dev/null || echo 1)" = "0" ] || FAILED+=("$f")
done

echo
echo "----------------------------------------------------------"
printf "%d files, %d checks passed, %ds\n" \
  "${#FILES[@]}" "$CHECKS" "$(( $(date +%s) - START ))"
if [ ${#FAILED[@]} -gt 0 ]; then
  echo "FAILED: ${FAILED[*]}"
  if [ "$VERBOSE" = "1" ]; then
    for f in "${FAILED[@]}"; do
      echo; echo "===== $f ====="; cat "$OUT/$f.log"
    done
  else
    echo "(run './run_tests.sh -v ${FAILED[0]%.py}' to see one in full)"
  fi
  exit 1
fi
echo "ALL PASS"
