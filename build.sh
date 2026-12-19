#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail

mode="${1:-check}"
case "$mode" in
  check|images) ;;
  *) echo 'Usage: bash device/xiaomi/emerald/build.sh [check|images]' >&2; exit 2 ;;
esac
if [[ ! -f build/envsetup.sh || ! -d system/sepolicy ]]; then
  echo 'Run this from the root of a complete Android 16 AOSP checkout.' >&2
  exit 2
fi
if [[ "$(uname -s)" != Linux ]]; then
  echo 'The Android build requires Linux. The local Python checks can run on Windows.' >&2
  exit 2
fi
device_path="device/xiaomi/emerald"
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

# AOSP's shell helpers refer to optional unset environment variables. Leave
# nounset disabled while calling those helpers; errexit/pipefail stay enabled.
set +u
set +e
source build/envsetup.sh
lunch "${EMERALD_PRODUCT:-lineage_emerald}-${EMERALD_RELEASE:-bp4a}-userdebug"
set -e
policy_version="$(get_build_var PLATFORM_SEPOLICY_VERSION)"
if [[ "$policy_version" != 202504 ]]; then
  echo "This bring-up pins SELinux API 202504; checkout reports $policy_version." >&2
  echo 'Use a matching Android 16 checkout or port and validate compatibility mappings first.' >&2
  exit 2
fi
function emerald_make() {
  build/soong/soong_ui.bash --make-mode -j"${EMERALD_JOBS:-4}" "$@"
}
emerald_make nothing
emerald_make surfaceflinger emerald-mbrain-service emerald-mbrain-framework-manifest emerald_mtk_sf_ext_test
emerald_make selinux_policy secilc sepolicy-analyze checkvintf \
  apexd_host deapexer debugfs fsck.erofs
build_vintf_ok=true
if ! emerald_make check-vintf-all; then
  build_vintf_ok=false
  echo 'Build VINTF failed. Continuing only to collect checks using the actual stock vendor.' >&2
fi
product_out="$(get_abs_build_var PRODUCT_OUT)"
host_bin="$(get_abs_build_var HOST_OUT_EXECUTABLES)"
python3 "$device_path/tools/check_built_tree.py" \
  --product-out "$product_out" --host-bin "$host_bin"
if [[ "$build_vintf_ok" != true ]]; then
  echo 'Build VINTF failed; image generation is blocked.' >&2
  exit 1
fi
if [[ "$mode" == images ]]; then
  emerald_make bootimage vendorbootimage systemimage systemextimage productimage vendorimage \
    vendor_dlkmimage system_dlkmimage odm_dlkmimage
  python3 "$device_path/tools/check_dlkm_images.py" "$product_out" \
    --fsck-erofs "$host_bin/fsck.erofs" --simg2img "$host_bin/simg2img"
  python3 "$device_path/tools/check_recovery_vendor_boot.py" \
    --aosp-root "$PWD" --report "$product_out/recovery-validation.json"
fi
