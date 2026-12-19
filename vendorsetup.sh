#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# envsetup discovers this hook on ROMs that permit device vendorsetup scripts.
_emerald_prepare_compatibility() (
    local device_path=device/xiaomi/emerald
    [[ -f "$device_path/tools/apply_recovery_policy_compat.py" ]] || return 0
    python3 "$device_path/tools/apply_lineage_policy.py" --aosp-root "$PWD" || return
    python3 "$device_path/tools/apply_recovery_policy_compat.py" --aosp-root "$PWD" || return
    python3 "$device_path/tools/apply_framework_patches.py" --aosp-root "$PWD" || return
    python3 "$device_path/tools/apply_blast_queue_fix.py" "$PWD" || return
    python3 "$device_path/tools/apply_mi_ext_fix.py" "$PWD" || return
    python3 "$device_path/tools/apply_ueventd_compat.py" "$PWD" || return
    python3 "$device_path/tools/apply_fod_engine_compat.py" "$PWD" || return
    python3 "$device_path/tools/apply_os3_vibrator_compat.py" "$PWD" || return
    python3 "$device_path/tools/apply_vendor_boot_make_fix.py" "$PWD" || return
    python3 "$device_path/tools/apply_vendor_files.py" "$PWD" || return
)
if _emerald_prepare_compatibility; then
    unset -f _emerald_prepare_compatibility
else
    unset -f _emerald_prepare_compatibility
    echo 'Emerald compatibility preparation failed; review the error above.' >&2
    return 1
fi
