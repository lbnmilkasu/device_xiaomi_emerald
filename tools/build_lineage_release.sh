#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Run from a synced Lineage-based Android 17 checkout; existing out is retained.
set -eo pipefail
cd "$(dirname "$0")/../../../.."
test -f build/envsetup.sh
device_path=device/xiaomi/emerald
report_root="$(dirname "$PWD")/emerald-os3-transfer"
mkdir -p "$report_root"
report_dir="$report_root/lineage-rebuild-$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$report_dir"
export EMERALD_BUILD_REPORT_DIR="$report_dir"
python3 - "$report_root/latest-lineage-rebuild.json" "$report_dir" <<'PY'
import json,sys,time,os
from pathlib import Path
product = (os.getenv('EMERALD_PRODUCT') or 'lineage_emerald') + '-' + (os.getenv('EMERALD_RELEASE') or 'cp2a') + '-userdebug'
r={'status':'preflight','driver_pid':os.getppid(),'started_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'report_dir':sys.argv[2],'product':product,'target':'bacon','out_cleaned':False}
Path(sys.argv[1]).write_text(json.dumps(r,indent=2)+'\n')
PY
exec > >(tee "$report_dir/build.log") 2>&1
function record_failure() {
    local result=$?
    if [[ "$result" != 0 ]]; then
        python3 - "$report_root/latest-lineage-rebuild.json" "$result" <<'PY'
import json,sys,time
from pathlib import Path
p=Path(sys.argv[1]);r=json.loads(p.read_text());r.update(status='failed',exit_code=int(sys.argv[2]),finished_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()));p.write_text(json.dumps(r,indent=2)+'\n')
PY
    fi
}
trap record_failure EXIT
printf 'Build report: %s\n' "$report_dir"
python3 "$device_path/tools/verify_stock.py"
python3 -m unittest discover -s "$device_path/tools" -p 'test_*.py'
python3 "$device_path/tools/apply_lineage_policy.py" --aosp-root "$PWD"
python3 "$device_path/tools/apply_recovery_policy_compat.py" --aosp-root "$PWD"
python3 "$device_path/tools/apply_framework_patches.py" --aosp-root "$PWD"
python3 "$device_path/tools/apply_blast_queue_fix.py" "$PWD"
python3 "$device_path/tools/apply_mi_ext_fix.py" "$PWD"
python3 "$device_path/tools/apply_ueventd_compat.py" "$PWD"
python3 "$device_path/tools/apply_fod_engine_compat.py" "$PWD"
python3 "$device_path/tools/apply_os3_vibrator_compat.py" "$PWD"
python3 "$device_path/tools/apply_vendor_boot_make_fix.py" "$PWD"
python3 "$device_path/tools/apply_vendor_files.py" "$PWD"
set +u
if [[ "${TARGET_PRODUCT:-}" == "${EMERALD_PRODUCT:-lineage_emerald}" && "${TARGET_BUILD_VARIANT:-}" == userdebug ]]; then
    printf 'Reusing configured %s %s build environment\n' "$TARGET_PRODUCT" "$TARGET_BUILD_VARIANT"
else
    # ROM envsetup helpers may use informational pipelines that return SIGPIPE.
    set +e
    set +o pipefail
    source build/envsetup.sh
    lunch "${EMERALD_PRODUCT:-lineage_emerald}-${EMERALD_RELEASE:-cp2a}-userdebug"
    setup_result=$?
    set -eo pipefail
    test "$setup_result" = 0
fi
overlay_order="$(build/soong/soong_ui.bash --dumpvar-mode PRODUCT_PACKAGE_OVERLAYS | tail -n 1)"
printf 'Product overlay priority: %s\n' "$overlay_order"
if [[ "${overlay_order%% *}" != device/xiaomi/emerald/overlays ]]; then
    echo 'Emerald overlay must precede inherited ROM resources.' >&2
    exit 1
fi
python3 - "$report_root/latest-lineage-rebuild.json" <<'PY'
import json,sys
from pathlib import Path
p=Path(sys.argv[1]);r=json.loads(p.read_text());r['status']='building';p.write_text(json.dumps(r,indent=2)+'\n')
PY
set +e
build/soong/soong_ui.bash --make-mode -j"${EMERALD_JOBS:-4}" bootimage vendorbootimage
code=$?
if [[ "$code" == 0 ]]; then
    python3 "$device_path/tools/check_recovery_vendor_boot.py" \
        --aosp-root "$PWD" --report "$report_dir/recovery-validation.json"
    code=$?
fi
if [[ "$code" == 0 ]]; then
    build/soong/soong_ui.bash --make-mode -j"${EMERALD_JOBS:-4}" bacon
    code=$?
fi
if [[ "$code" == 0 ]]; then
    python3 "$device_path/tools/package_firmware.py" "${OUT_DIR:-out}/target/product/emerald"
    code=$?
fi
set -e
python3 - "$report_root/latest-lineage-rebuild.json" "$code" <<'PY'
import json,sys,time
from pathlib import Path
p=Path(sys.argv[1]);r=json.loads(p.read_text());r.update(status='build_passed' if sys.argv[2]=='0' else 'build_failed',build_exit=int(sys.argv[2]),finished_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()));p.write_text(json.dumps(r,indent=2)+'\n')
PY
printf 'BUILD_EXIT=%s\n' "$code"
exit "$code"
