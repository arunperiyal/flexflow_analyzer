#!/bin/bash
#SBATCH -J main{CASE_NAME}              # name of the job
#SBATCH -p medium                       # partition: standard, standard-low, gpu, hm, shared, medium
#SBATCH -n 120                          # number of processes/tasks
#SBATCH --ntasks-per-node=40            # tasks per node
#SBATCH -t 72:00:00                     # walltime in HH:MM:SS (Max: 72:00:00)

# =============================================================================
# FlexFlow Main Simulation Script Template
# =============================================================================
# This script runs the main FlexFlow simulation (mpiSimflow)
#
# The script auto-detects PROBLEM and RUN_DIR from simflow.config
# Before running, it archives the previous run's output as the next run number:
# .othd/.oisd into othd_files/archive/, oisd_files/archive/ and .rcv into
# rcv_files/ (`case organise history` cleans and joins them)
#
# Usage:
#   sbatch mainFlex.sh
# =============================================================================

# Change to the submission directory (SLURM runs scripts from a temp location)
cd "$SLURM_SUBMIT_DIR"

# -----------------------------------------------------------------------------
# Load environment (paths to executables, modules)
# -----------------------------------------------------------------------------

source "${SLURM_SUBMIT_DIR}/simflow_env.sh"

# -----------------------------------------------------------------------------
# Parse simflow.config for default values
# -----------------------------------------------------------------------------

CONFIG_FILE="simflow.config"

if [ ! -f "$CONFIG_FILE" ]; then
    echo "Error: simflow.config not found in current directory"
    exit 1
fi

# Extract problem name from config
# Handles both: problem = riser  and  problem = "riser"
PROBLEM=$(grep -oP '^\s*problem\s*=\s*"?\K[^"#\s]+' "$CONFIG_FILE" | head -1)
if [ -z "$PROBLEM" ]; then
    echo "Error: Could not find 'problem' in simflow.config"
    exit 1
fi

# Extract run directory from config
# Handles both: dir = ./RUN_1  and  dir = "RUN_1"
RUN_DIR=$(grep -oP '^\s*dir\s*=\s*"?\K[^"#\s]+' "$CONFIG_FILE" | head -1)
if [ -z "$RUN_DIR" ]; then
    echo "Warning: Could not find 'dir' in simflow.config, using 'SIMFLOW_DATA'"
    RUN_DIR="SIMFLOW_DATA"
fi

# -----------------------------------------------------------------------------
# Case notes: .casestatus.md (`case status`)
# -----------------------------------------------------------------------------
# The job adds its own lines to the ## Log section -- started, resumed from,
# ended -- and sets the state. Never fatal: a job does not fail over its notes.

CASESTATUS="${SLURM_SUBMIT_DIR:-$PWD}/.casestatus.md"

casestatus_log() {
    local f="$CASESTATUS" line tmp="$CASESTATUS.tmp.$$"
    line="- $(date '+%Y-%m-%d %H:%M')  $*"
    if [ ! -f "$f" ]; then
        printf -- '---\nstate: new\ntags: []\n---\n# %s\n\n## Notes\n\n## Log\n' \
            "$(basename "${SLURM_SUBMIT_DIR:-$PWD}")" > "$f" 2>/dev/null || return 0
    fi
    # at the end of the ## Log section, before the next heading (made if absent)
    awk -v line="$line" '
        inlog && /^##? / { print line; for (i = 0; i < nb; i++) print ""; if (!nb) print ""
                           nb = 0; inlog = 0; done = 1 }
        inlog && /^[ \t]*$/ { nb++; next }
        inlog { for (i = 0; i < nb; i++) print ""; nb = 0 }
        { print }
        $0 == "## Log" && !done { inlog = 1 }
        END { if (inlog) print line; else if (!done) { print ""; print "## Log"; print line } }
    ' "$f" > "$tmp" 2>/dev/null && mv -f "$tmp" "$f" || rm -f "$tmp"
    return 0
}

# casestatus_state STATE: set the header's state, and log the change
casestatus_state() {
    local f="$CASESTATUS" old tmp="$CASESTATUS.tmp.$$"
    [ -f "$f" ] || casestatus_log "notes started by job ${SLURM_JOB_ID:-?}"
    old=$(awk '/^---[ \t]*$/ { if (++n == 2) exit; next }
               n == 1 && /^state:/ { sub(/^state:[ \t]*/, ""); sub(/[ \t]+#.*/, ""); print; exit }' "$f")
    [ "$old" = "$1" ] && return 0
    awk -v s="$1" '/^---[ \t]*$/ { n++ }
                   n == 1 && /^state:/ && !d { print "state: " s; d = 1; next } { print }' \
        "$f" > "$tmp" 2>/dev/null && mv -f "$tmp" "$f" || rm -f "$tmp"
    casestatus_log "state: ${old:--} -> $1"
}

# -----------------------------------------------------------------------------
# Display job configuration
# -----------------------------------------------------------------------------

echo "=========================================="
echo "FlexFlow Main Simulation Job"
echo "=========================================="
echo "Problem:      $PROBLEM"
echo "Run Dir:      $RUN_DIR"
echo "Processes:    $SLURM_NTASKS"
echo "CPUs/Task:    ${SLURM_CPUS_PER_TASK:-1}"
echo "Tasks/Node:   ${SLURM_NTASKS_PER_NODE:-N/A}"
echo "=========================================="
echo ""

# >>> watcher >>>
# -----------------------------------------------------------------------------
# Watcher: runs beside the solver for a run nobody will log in to look at
# -----------------------------------------------------------------------------
# With WATCH=1, every WATCH_EVERY seconds: `auto apply all` for this case
# (history, uploads to WATCH_REMOTE, a post job). It deletes nothing unless
# WATCH_DELETE=1: then each round also removes the PLTs (ASCII and binary) and
# .out of steps whose binary PLT is verified on the remote, and thins the .rst
# (keep_rst, keep_newest_rst). A round
# that fails is logged in watch.log and tried again. `touch STOP` in the case
# folder ends it.
WATCH=0
WATCH_DELETE=0
WATCH_EVERY=${WATCH_EVERY:-10800}       # between rounds
WATCH_LIMIT=${WATCH_LIMIT:-10800}       # a round longer than this is stopped
WATCH_REMOTE=${WATCH_REMOTE:-cloud}
CHAIN_MAX=${CHAIN_MAX:-10}              # follow-on jobs at most
QUOTA_STOP=${QUOTA_STOP:-95}            # no follow-on at this % of the disk quota
SACCT_WAIT=${SACCT_WAIT:-30}            # between looks for how the last job ended
WATCH_PID=""

watch_log() { echo "$(date '+%F %T')  $*" >> "$SLURM_SUBMIT_DIR/watch.log"; }

# Sets FF_PYTHON and FF_MAIN (both may be given in the environment) from the
# installed `caspian` or `flexflow` launcher
watch_find_caspian() {
    local launcher dir env base
    launcher=$(command -v caspian || command -v flexflow)
    if [ -z "${FF_MAIN:-}" ] && [ -n "$launcher" ]; then
        dir=$(sed -n 's/^FLEXFLOW_DIR="\{0,1\}\([^"]*\).*/\1/p' "$launcher" | head -1)
        FF_MAIN=${dir:+$dir/main.py}
    fi
    if [ -z "${FF_PYTHON:-}" ] && [ -n "$launcher" ]; then
        env=$(sed -n 's/^CONDA_ENV="\{0,1\}\([^"]*\).*/\1/p' "$launcher" | head -1)
        for base in "$HOME/.conda" "$HOME/miniconda3" "$HOME/anaconda3" "$HOME/miniforge3"; do
            [ -x "$base/envs/${env:-flexflow_env}/bin/python" ] \
                && FF_PYTHON="$base/envs/${env:-flexflow_env}/bin/python" && break
        done
    fi
    [ -f "${FF_MAIN:-}" ] && [ -x "${FF_PYTHON:-}" ]
}

watcher() {
    local child="" case_dir="$SLURM_SUBMIT_DIR" delete=()
    [ "$WATCH_DELETE" = 1 ] && delete=(--delete-run-files)
    trap '[ -n "$child" ] && kill "$child" 2>/dev/null; wait; exit 0' TERM
    watch_log "watcher of job ${SLURM_JOB_ID:-?}: every ${WATCH_EVERY}s, to ${WATCH_REMOTE}"
    while :; do
        sleep "$WATCH_EVERY" & child=$!
        wait "$child"
        [ -f "$case_dir/STOP" ] && break
        watch_log "round started"
        # from the folder of cases, where .cases.yml is
        ( cd "$case_dir/.." && exec timeout "$WATCH_LIMIT" "$FF_PYTHON" "$FF_MAIN" \
            auto apply all --case "$(basename "$case_dir")" --remote "$WATCH_REMOTE" "${delete[@]}" --yes \
        ) >> "$case_dir/watch.log" 2>&1 & child=$!
        wait "$child" && watch_log "round done" \
            || watch_log "round failed (exit $?): tried again in ${WATCH_EVERY}s"
    done
    watch_log "STOP file: the watcher ends"
}

watch_start() {
    [ "$WATCH" = 1 ] || return 0
    if ! watch_find_caspian; then
        watch_log "caspian not found (set FF_PYTHON and FF_MAIN): no watcher for this job"
        return 0
    fi
    watcher &
    WATCH_PID=$!
}

watch_stop() {
    [ -n "$WATCH_PID" ] || return 0
    kill "$WATCH_PID" 2>/dev/null
    wait "$WATCH_PID" 2>/dev/null
    WATCH_PID=""
}
# --- where a follow-on job resumes from --------------------------------------

# The last tsId of the run: the live .othd, else the newest numbered one kept
chain_last_tsid() {
    local f="$RUN_DIR/$PROBLEM.othd" n
    if [ ! -f "$f" ]; then
        n=$(ls othd_files/archive othd_files/cleaned 2>/dev/null \
            | sed -n "s/^${PROBLEM}\([0-9][0-9]*\)\.othd\$/\1/p" | sort -n | tail -1)
        f="othd_files/archive/$PROBLEM$n.othd"
        [ -f "$f" ] || f="othd_files/cleaned/$PROBLEM$n.othd"
    fi
    grep '^tsId ' "$f" 2>/dev/null | tail -1 | awk '{print $2}'
}

# The step of the newest .rst set that can be trusted: every one of its nsg
# parts there and not short of that part's size in the other sets, and a step
# the solver had moved past (the set of the last tsId may be half written).
# Fails when there is none: the last tsId alone is not a place to resume from.
chain_resume_step() {
    local nsg last
    nsg=$(grep -oP '^\s*nsg\s*=\s*\K\d+' "$CONFIG_FILE" | head -1)
    [ -n "$nsg" ] || nsg=$(grep -oP '^\s*np\s*=\s*\K\d+' "$CONFIG_FILE" | head -1)
    last=$(chain_last_tsid)
    [ -n "$nsg" ] && [ -n "$last" ] || return 1
    find "$RUN_DIR/" -maxdepth 1 -name "$PROBLEM.*.rst" -printf '%f %s\n' 2>/dev/null \
        | awk -v p="$PROBLEM." -v nsg="$nsg" -v last="$last" '
            index($1, p) == 1 {
                rest = substr($1, length(p) + 1)
                if (rest !~ /^[0-9]+_[0-9]+\.rst$/) next
                split(rest, a, /[_.]/); t = a[1] + 0; k = a[2] + 0
                size[t, k] = $2 + 0; steps[t] = 1
                if ($2 + 0 > max[k]) max[k] = $2 + 0
            }
            END {
                best = -1
                for (t in steps) {
                    if (t + 0 >= last + 0 || t + 0 <= best) continue
                    ok = 1
                    for (k = 0; k < nsg; k++)
                        if (!((t, k) in size) || size[t, k] == 0 || size[t, k] < 0.95 * max[k]) ok = 0
                    if (ok) best = t + 0
                }
                if (best < 0) exit 1
                print best
            }'
}

# chain_set_restart STEP: simflow.config resumes from that step
chain_set_restart() {
    local key value
    for key in restartTsId restartFlag; do
        value=$1
        [ "$key" = restartFlag ] && value=1
        if grep -q "^#*[[:space:]]*$key[[:space:]]*=" "$CONFIG_FILE"; then
            sed -i "s/^#*[[:space:]]*$key[[:space:]]*=.*/$key = $value/" "$CONFIG_FILE" || return 1
        else
            printf '\n%s = %s\n' "$key" "$value" >> "$CONFIG_FILE" || return 1
        fi
    done
}
# --- the follow-on job --------------------------------------------------------
# A job with WATCH=1 submits the next one as it starts, to run after it however
# it ends (afterany): it exists even if the node is lost. That job has
# CHAIN_PARENT set, and picks its own restart step before anything else.

chain_begin() {
    [ -n "${CHAIN_PARENT:-}" ] || return 0
    local step why
    why=$(chain_why_not)
    [ -z "$why" ] || chain_end "$why"
    step=$(chain_resume_step) && chain_set_restart "$step" \
        || chain_end "simflow.config could not be set to resume"
    echo "Follow-on of job $CHAIN_PARENT: resuming from step $step"
}

# Percent of the disk quota in use; nothing when it cannot be told
chain_quota_percent() {
    lfs quota -q -u "${USER:-$(id -un)}" "$SLURM_SUBMIT_DIR" 2>/dev/null | tr -s ' \t\n' '\n' \
        | grep -E '^[0-9]+\*?$' | tr -d '*' \
        | awk 'NR == 1 { used = $1 } NR == 2 && $1 > 0 { printf "%d\n", used * 100 / $1 }'
}

# How job $1 ended. SLURM's records can lag behind the start of the job that
# waited for it, so a state still running, or none, is looked at again (10 times).
chain_parent_state() {
    local state n
    for n in 1 2 3 4 5 6 7 8 9 10; do
        state=$(sacct -X -n -j "$1" -o State 2>/dev/null | awk '{print $1; exit}')
        case "$state" in
            ""|PENDING|RUNNING|COMPLETING) [ "$n" = 10 ] || sleep "$SACCT_WAIT" ;;
            *) break ;;
        esac
    done
    echo "$state"
}

# Why this follow-on job should not run; nothing when it should. Changes nothing.
chain_why_not() {
    local state last max step other pct
    [ -f "$SLURM_SUBMIT_DIR/STOP" ] && { echo "there is a STOP file"; return; }
    [ "${CHAIN_COUNT:-0}" -le "$CHAIN_MAX" ] || { echo "the limit of $CHAIN_MAX follow-on jobs is reached"; return; }
    state=$(chain_parent_state "$CHAIN_PARENT")
    case "$state" in
        COMPLETED|TIMEOUT|NODE_FAIL|PREEMPTED) ;;
        "") echo "how job $CHAIN_PARENT ended cannot be read"; return ;;
        *)  echo "job $CHAIN_PARENT ended $state"; return ;;
    esac
    other=$(squeue -h -u "${USER:-$(id -un)}" -t RUNNING -o '%i|%j|%Z' 2>/dev/null \
        | awk -F'|' -v me="$SLURM_JOB_ID" -v dir="$SLURM_SUBMIT_DIR" \
              '$1 != me && $2 ~ /^main/ && $3 == dir { print $1; exit }')
    [ -z "$other" ] || { echo "main job $other is already running in this case"; return; }
    last=$(chain_last_tsid)
    max=$(grep -oP 'maxTimeSteps\s*=\s*\K\d+' "$PROBLEM.def" 2>/dev/null | head -1)
    [ -z "$last" ] || [ -z "$max" ] || [ "$last" -lt "$max" ] || { echo "the run is done ($last of $max)"; return; }
    step=$(chain_resume_step) || { echo "no whole .rst set to resume from"; return; }
    [ "$step" -gt "${CHAIN_START:-0}" ] || { echo "no progress: job $CHAIN_PARENT started at ${CHAIN_START:-0} and the newest whole set is $step"; return; }
    pct=$(chain_quota_percent)
    [ -z "$pct" ] || [ "$pct" -lt "$QUOTA_STOP" ] || { echo "the disk quota is at $pct%"; return; }
}

# chain_final WHY: no watcher will run again, so one last round archives and
# sends what the last job left. The solver is not running here, so this job is
# left out of the queue caspian reads. Nothing is deleted after a failed job.
chain_final() {
    [ "$WATCH" = 1 ] && [ ! -f "$SLURM_SUBMIT_DIR/STOP" ] || return 0
    case "$1" in "main job "*) return 0 ;; esac     # that job has its own watcher
    watch_find_caspian || { watch_log "caspian not found: no last round"; return 0; }
    local delete=()
    case "$1" in
        "job "*|"how job "*) ;;
        *) [ "$WATCH_DELETE" = 1 ] && delete=(--delete-run-files) ;;
    esac
    watch_log "last round started"
    ( cd "$SLURM_SUBMIT_DIR/.." && CASPIAN_IGNORE_JOB="$SLURM_JOB_ID" exec timeout "$WATCH_LIMIT" \
        "$FF_PYTHON" "$FF_MAIN" auto apply all --case "$(basename "$SLURM_SUBMIT_DIR")" \
        --remote "$WATCH_REMOTE" "${delete[@]}" --yes ) >> "$SLURM_SUBMIT_DIR/watch.log" 2>&1 \
        && watch_log "last round done: if it submitted a post job, run auto apply again after it" \
        || watch_log "last round failed (exit $?): run auto apply by hand"
}

# chain_end WHY: this follow-on job does not run; no further one is submitted
chain_end() {
    echo "Follow-on job not run: $*"
    watch_log "job ${SLURM_JOB_ID:-?} not run: $*"
    casestatus_log "main job ${SLURM_JOB_ID:-?} (follow-on of $CHAIN_PARENT) not run: $*"
    case "$*" in
        "the run is done"*) casestatus_state done ;;
        *) casestatus_state stopped ;;
    esac
    chain_final "$*"
    exit 0
}

# chain_submit START: submit the job that follows this one, which starts at START
chain_submit() {
    [ "$WATCH" = 1 ] && [ ! -f "$SLURM_SUBMIT_DIR/STOP" ] || return 0
    local script id
    script=$(scontrol show job "$SLURM_JOB_ID" 2>/dev/null | sed -n 's/^ *Command=//p' | awk '{print $1}')
    [ -f "$script" ] || script="$SLURM_SUBMIT_DIR/mainFlex.sh"
    if id=$(sbatch --parsable --dependency=afterany:"$SLURM_JOB_ID" \
            --export=ALL,CHAIN_PARENT="$SLURM_JOB_ID",CHAIN_COUNT=$(( ${CHAIN_COUNT:-0} + 1 )),CHAIN_START="${1:-0}" \
            "$script" 2>&1); then
        watch_log "follow-on job ${id%%;*} submitted, to start after ${SLURM_JOB_ID}"
        casestatus_log "follow-on job ${id%%;*} submitted (after ${SLURM_JOB_ID})"
    else
        watch_log "the follow-on job was NOT submitted: $id"
        casestatus_log "the follow-on job was NOT submitted: $id"
    fi
}
# <<< watcher <<<

# a follow-on job picks its restart step before anything is moved
chain_begin

# -----------------------------------------------------------------------------
# Archive previous output files (if any exist)
# -----------------------------------------------------------------------------

echo "Step 1: Archiving previous output files..."

mkdir -p othd_files/archive
mkdir -p oisd_files/archive
mkdir -p rcv_files

# The highest run number kept: in archive/, in cleaned/ (archive/ pruned), or
# directly in othd_files/ (the layout before archive/)
last_run() {
    ls othd_files/archive othd_files/cleaned othd_files \
       oisd_files/archive oisd_files/cleaned oisd_files rcv_files 2>/dev/null \
        | sed -n "s/^${PROBLEM}\([0-9][0-9]*\)\.\(othd\|oisd\|rcv\)\$/\1/p" | sort -n | tail -1
}

# Archive previous run's output if it exists
# .othd, .oisd, and .rcv are all archived together as a set, under one number
if [ -f "${RUN_DIR}/${PROBLEM}.othd" ]; then
    run_n=$(last_run)
    run_n=$(( ${run_n:-0} + 1 ))

    mv "${RUN_DIR}/${PROBLEM}.othd" "othd_files/archive/${PROBLEM}${run_n}.othd"
    [ -f "${RUN_DIR}/${PROBLEM}.oisd" ] \
        && mv "${RUN_DIR}/${PROBLEM}.oisd" "oisd_files/archive/${PROBLEM}${run_n}.oisd"

    if [ -f "${PROBLEM}.rcv" ]; then
        cp "${PROBLEM}.rcv" "rcv_files/${PROBLEM}${run_n}.rcv"
        echo "  ✓ Archived run ${run_n}: .othd, .oisd, .rcv"
    else
        echo "  ✓ Archived run ${run_n}: .othd, .oisd (no .rcv found)"
    fi
else
    echo "  No previous output files to archive"
fi

echo ""

# -----------------------------------------------------------------------------
# Auto-restart configuration (managed by 'run main --dependency')
# Set to 1 by flexflow-manager when chaining dependent jobs; resets on fresh submit
# -----------------------------------------------------------------------------
APPLY_RESTART=0

# (a follow-on job has set its restart step already)
if [ "$APPLY_RESTART" -eq 1 ] && [ -z "${CHAIN_PARENT:-}" ]; then
    echo "Step 1b: Configuring auto-restart..."

    LATEST_OTHD=$(ls -t othd_files/archive/*.othd othd_files/cleaned/*.othd othd_files/*.othd 2>/dev/null | head -1)
    if [ -z "$LATEST_OTHD" ]; then
        echo "Error: APPLY_RESTART=1 but no .othd files found under othd_files/"
        exit 1
    fi

    LAST_TSID=$(grep "^tsId " "$LATEST_OTHD" | tail -1 | awk '{print $2}')
    if [ -z "$LAST_TSID" ]; then
        echo "Error: Could not read tsId from $LATEST_OTHD"
        exit 1
    fi

    echo "  Last tsId: $LAST_TSID (from $(basename "$LATEST_OTHD"))"

    grep -q "restartTsId" "$CONFIG_FILE" \
        && sed -i "s/^#*[[:space:]]*restartTsId[[:space:]]*=.*/restartTsId = $LAST_TSID/" "$CONFIG_FILE" \
        || echo "restartTsId = $LAST_TSID" >> "$CONFIG_FILE"
    grep -q "restartFlag" "$CONFIG_FILE" \
        && sed -i "s/^#*[[:space:]]*restartFlag[[:space:]]*=.*/restartFlag = 1/" "$CONFIG_FILE" \
        || echo "restartFlag = 1" >> "$CONFIG_FILE"

    echo "  ✓ simflow.config updated: restartTsId = $LAST_TSID, restartFlag = 1"
    echo ""
fi

# -----------------------------------------------------------------------------
# Validate executables
# -----------------------------------------------------------------------------

if [ ! -x "$MPISIMFLOW" ]; then
    echo "Error: mpiSimflow not found or not executable: $MPISIMFLOW"
    exit 1
fi

# Set OpenMP threads
export OMP_NUM_THREADS=${OMP_NUM_THREADS:-$SLURM_CPUS_PER_TASK}

# -----------------------------------------------------------------------------
# Step 2: Run main simulation
# -----------------------------------------------------------------------------

# The restart as the run will see it (after any auto-restart above)
RESTART_FLAG=$(grep -oP '^\s*restartFlag\s*=\s*\K\d+' "$CONFIG_FILE" | head -1)
RESTART_TSID=$(grep -oP '^\s*restartTsId\s*=\s*\K\d+' "$CONFIG_FILE" | head -1)
MAX_STEPS=$(grep -oP 'maxTimeSteps\s*=\s*\K\d+' "${PROBLEM}.def" 2>/dev/null | head -1)
if [ "${RESTART_FLAG:-0}" != 0 ] && [ -n "$RESTART_TSID" ]; then
    casestatus_log "main job ${SLURM_JOB_ID:-?} started: resumed from ${RESTART_TSID} (np ${SLURM_NTASKS:-?})"
else
    casestatus_log "main job ${SLURM_JOB_ID:-?} started: from step 0 (np ${SLURM_NTASKS:-?})"
fi
casestatus_state running

[ "${RESTART_FLAG:-0}" != 0 ] && START_STEP=$RESTART_TSID || START_STEP=0
chain_submit "${START_STEP:-0}"

# The step the run got to, from the .othd it writes
last_step() {
    grep '^tsId ' "${RUN_DIR}/${PROBLEM}.othd" 2>/dev/null | tail -1 | awk '{print $2}'
}

# scancel and the walltime limit send SIGTERM first
trap 'casestatus_log "main job ${SLURM_JOB_ID:-?} stopped at step $(last_step): cancelled or out of walltime"
      casestatus_state stopped; exit 143' TERM

echo "Step 2: Running main simulation..."
echo "Command: $MPISIMFLOW -n $SLURM_NTASKS"
echo ""
echo "=========================================="
echo "Simulation Output:"
echo "=========================================="

watch_start
$MPISIMFLOW -n $SLURM_NTASKS

SIMFLOW_EXIT=$?
watch_stop

echo "=========================================="
echo ""

if [ $SIMFLOW_EXIT -ne 0 ]; then
    echo "Error: mpiSimflow failed with exit code $SIMFLOW_EXIT"
    casestatus_log "main job ${SLURM_JOB_ID:-?} failed at step $(last_step): mpiSimflow exit $SIMFLOW_EXIT"
    casestatus_state failed
    exit $SIMFLOW_EXIT
fi

STEP=$(last_step)
casestatus_log "main job ${SLURM_JOB_ID:-?} ended: exit 0 at step ${STEP:-?}${MAX_STEPS:+ of $MAX_STEPS}"
if [ -n "$STEP" ] && [ -n "$MAX_STEPS" ] && [ "$STEP" -ge "$MAX_STEPS" ]; then
    casestatus_state done
else
    casestatus_state stopped
fi

echo "✓ Simulation completed successfully"
echo ""

# -----------------------------------------------------------------------------
# Job Complete
# -----------------------------------------------------------------------------

echo "=========================================="
echo "Main simulation completed!"
echo "Output files in: $RUN_DIR"
echo "=========================================="

# Display next steps
echo ""
echo "Next steps:"
echo "  1. Check output files: ${PROBLEM}.othd, ${PROBLEM}.oisd"
echo "  2. Run postprocessing: run post"
echo ""

exit 0
