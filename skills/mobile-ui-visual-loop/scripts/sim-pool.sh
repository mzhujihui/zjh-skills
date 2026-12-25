#!/bin/bash
# Local atomic iOS simulator lock pool using mkdir locks with stale-PID recovery.
# Source from your UI snap/test script or invoke directly for diagnostics and testing.
#
# Environment variables:
#   SIM_LOCK_DIR   Override lock root directory (default: ~/.cache/ios-sim-pool/locks)
#   IOS_SIM_UDID   Optional explicit simulator UDID hint in error messages

SIM_POOL_HELD_LOCK=""
SIM_POOL_HELD_UDID=""

sim_pool_lock_root() {
    local root="${SIM_LOCK_DIR:-$HOME/.cache/ios-sim-pool/locks}"
    printf '%s\n' "$root"
}

sim_pool_normalize_udid() {
    printf '%s' "$1" | tr '[:lower:]' '[:upper:]'
}

sim_pool_lock_path() {
    local udid_upper
    udid_upper="$(sim_pool_normalize_udid "$1")"
    printf '%s/%s.lock\n' "$(sim_pool_lock_root)" "$udid_upper"
}

sim_pool_python() {
    if command -v python3 >/dev/null 2>&1; then
        printf 'python3\n'
    elif [[ -x /usr/bin/python3 ]]; then
        printf '/usr/bin/python3\n'
    else
        printf 'python3\n'
    fi
}

sim_pool_read_owner_field() {
    local lock_dir="$1"
    local field="$2"
    local owner_file="$lock_dir/owner"
    [[ -f "$owner_file" ]] || return 1
    awk -F= -v k="$field" '$1 == k { sub(/^[^=]*=/, ""); print; exit }' "$owner_file" 2>/dev/null
}

sim_pool_describe_owner() {
    local lock_dir="$1"
    if [[ ! -f "$lock_dir/owner" ]]; then
        printf 'unknown (owner metadata missing)'
        return 0
    fi
    local pid time wt
    pid="$(sim_pool_read_owner_field "$lock_dir" "pid" || true)"
    time="$(sim_pool_read_owner_field "$lock_dir" "time" || true)"
    wt="$(sim_pool_read_owner_field "$lock_dir" "worktree" || true)"
    printf 'pid=%s time=%s worktree=%s' "${pid:-?}" "${time:-?}" "${wt:-?}"
}

sim_pool_lock_age_seconds() {
    local lock_dir="$1"
    local py
    py="$(sim_pool_python)"
    "$py" - "$lock_dir" <<'PY' 2>/dev/null || echo 999
import os, sys, time
try:
    st = os.stat(sys.argv[1])
    print(int(max(0, time.time() - st.st_mtime)))
except OSError:
    print(999)
PY
}

# Returns 0 if the lock is currently held by a live process (or freshly created without owner yet),
# returns 1 if the lock is stale and safe to reclaim.
sim_pool_is_active_lock() {
    local lock_dir="$1"
    [[ -d "$lock_dir" ]] || return 1

    local pid
    pid="$(sim_pool_read_owner_field "$lock_dir" "pid" || true)"
    if [[ -z "$pid" ]]; then
        # Brief grace period while the winning process writes its owner file right after mkdir.
        local age
        age="$(sim_pool_lock_age_seconds "$lock_dir")"
        if [[ "$age" =~ ^[0-9]+$ && "$age" -lt 2 ]]; then
            return 0
        fi
        return 1
    fi

    if [[ ! "$pid" =~ ^[0-9]+$ ]]; then
        return 1
    fi

    if kill -0 "$pid" 2>/dev/null; then
        return 0
    fi
    return 1
}

sim_pool_reclaim_stale() {
    local lock_dir="$1"
    [[ -d "$lock_dir" ]] || return 0
    if sim_pool_is_active_lock "$lock_dir"; then
        return 1
    fi
    local tomb="${lock_dir}.stale.$$.$RANDOM"
    if mv "$lock_dir" "$tomb" 2>/dev/null; then
        rm -rf "$tomb" 2>/dev/null || true
        return 0
    fi
    return 1
}

sim_pool_write_owner() {
    local lock_dir="$1"
    local worktree_name="${2:-unknown}"
    local owner_pid="${3:-$$}"
    local now_iso
    now_iso="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    local tmp="$lock_dir/owner.tmp.$$"
    printf 'pid=%s\ntime=%s\nworktree=%s\n' "$owner_pid" "$now_iso" "$worktree_name" > "$tmp"
    mv "$tmp" "$lock_dir/owner"
}

sim_pool_try_lock() {
    local raw_udid="$1"
    local worktree_name="${2:-unknown}"
    local owner_pid="${3:-$$}"
    local udid_upper
    udid_upper="$(sim_pool_normalize_udid "$raw_udid")"
    local root
    root="$(sim_pool_lock_root)"
    mkdir -p "$root"
    local lock_dir="$root/$udid_upper.lock"

    local attempt
    for attempt in 1 2; do
        if mkdir "$lock_dir" 2>/dev/null; then
            sim_pool_write_owner "$lock_dir" "$worktree_name" "$owner_pid"
            SIM_POOL_HELD_LOCK="$lock_dir"
            SIM_POOL_HELD_UDID="$udid_upper"
            return 0
        fi
        if sim_pool_reclaim_stale "$lock_dir"; then
            continue
        fi
        return 1
    done
    return 1
}

sim_pool_release() {
    local owner_pid="${1:-$$}"
    local lock_dir="${2:-$SIM_POOL_HELD_LOCK}"
    if [[ -z "$lock_dir" || ! -d "$lock_dir" ]]; then
        SIM_POOL_HELD_LOCK=""
        SIM_POOL_HELD_UDID=""
        return 0
    fi
    local recorded_pid
    recorded_pid="$(sim_pool_read_owner_field "$lock_dir" "pid" || true)"
    if [[ -z "$recorded_pid" || "$recorded_pid" == "$owner_pid" ]]; then
        rm -rf "$lock_dir" 2>/dev/null || true
    fi
    if [[ "$lock_dir" == "$SIM_POOL_HELD_LOCK" ]]; then
        SIM_POOL_HELD_LOCK=""
        SIM_POOL_HELD_UDID=""
    fi
    return 0
}

sim_pool_acquire_exact() {
    local raw_udid="$1"
    local worktree_name="${2:-unknown}"
    local owner_pid="${3:-$$}"
    local udid_upper
    udid_upper="$(sim_pool_normalize_udid "$raw_udid")"
    local lock_dir
    lock_dir="$(sim_pool_lock_path "$udid_upper")"

    if sim_pool_try_lock "$udid_upper" "$worktree_name" "$owner_pid"; then
        return 0
    fi

    local desc
    desc="$(sim_pool_describe_owner "$lock_dir")"
    printf 'Error: Simulator %s is locked by another active process (%s). Lock: %s\n' \
        "$udid_upper" "$desc" "$lock_dir" >&2
    return 1
}

# Echoes the candidate booted iPhone simulators (falling back to any booted available simulator
# when none have "iPhone" in their name), one "<UDID>\t<NAME>\t<RUNTIME>" per line.
sim_pool_list_booted_candidates() {
    local devices_json="$1"
    local py
    py="$(sim_pool_python)"
    "$py" - "$devices_json" <<'PY'
import json
import sys

data = json.loads(sys.argv[1])
iphones = []
others = []
for runtime, devices in data.get("devices", {}).items():
    for dev in devices:
        if not dev.get("isAvailable", True) or dev.get("state") != "Booted":
            continue
        name = str(dev.get("name", "Unknown")).replace("\t", " ")
        udid = str(dev.get("udid", "")).upper()
        if not udid:
            continue
        entry = (udid, name, runtime)
        if "iphone" in name.lower():
            iphones.append(entry)
        else:
            others.append(entry)

candidates = iphones if iphones else others
for udid, name, runtime in candidates:
    print(f"{udid}\t{name}\t{runtime}")
PY
}

# Acquires the first unlocked booted simulator from devices_json.
# Prints the acquired UPPERCASE UDID to stdout.
sim_pool_acquire_any() {
    local devices_json="$1"
    local worktree_name="${2:-unknown}"
    local owner_pid="${3:-$$}"

    local candidates
    candidates="$(sim_pool_list_booted_candidates "$devices_json")" || return 1

    if [[ -z "$candidates" ]]; then
        printf '%s\n' \
            "Error: No booted iOS simulator found. Boot a simulator (xcrun simctl boot <UDID>), or configure a booted target via:" \
            "  - --udid <UDID>" \
            "  - IOS_SIM_UDID=<UDID>" \
            '  - mkdir -p .build && echo "<UDID>" > .build/sim-udid' >&2
        return 1
    fi

    local -a busy_lines=()
    local c_udid c_name c_runtime
    while IFS=$'\t' read -r c_udid c_name c_runtime; do
        [[ -n "$c_udid" ]] || continue
        if sim_pool_try_lock "$c_udid" "$worktree_name" "$owner_pid"; then
            printf '%s\n' "$c_udid"
            return 0
        fi
        local lock_dir desc
        lock_dir="$(sim_pool_lock_path "$c_udid")"
        desc="$(sim_pool_describe_owner "$lock_dir")"
        busy_lines+=("  - $c_name ($c_udid) [$c_runtime] locked by $desc")
    done <<< "$candidates"

    printf '%s\n' \
        "Error: All booted iOS simulators are currently locked by active processes:" \
        "${busy_lines[@]}" \
        'Specify a different simulator via --udid <UDID>, IOS_SIM_UDID=<UDID>, or `mkdir -p .build && echo "<UDID>" > .build/sim-udid`, or wait for a lock to be released.' >&2
    return 1
}

# Allow direct invocation for diagnostics or tests.
if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
    set -euo pipefail
    cmd="${1:-}"
    shift || true
    case "$cmd" in
        -h|--help)
            printf 'Usage: %s {lock-root|try-lock|acquire-exact|acquire-any|release|describe} ...\n' "$0"
            ;;
        lock-root) sim_pool_lock_root ;;
        try-lock) sim_pool_try_lock "$@" ;;
        acquire-exact) sim_pool_acquire_exact "$@" ;;
        acquire-any) sim_pool_acquire_any "$@" ;;
        release) sim_pool_release "$@" ;;
        describe) sim_pool_describe_owner "$(sim_pool_lock_path "$1")" ; printf '\n' ;;
        *)
            printf 'Usage: %s {lock-root|try-lock|acquire-exact|acquire-any|release|describe} ...\n' "$0" >&2
            exit 2
            ;;
    esac
fi
