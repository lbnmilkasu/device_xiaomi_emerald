#!/usr/bin/env python3
"""Preserve emerald's stock SELinux contracts alongside Lineage's policy."""
import argparse
from pathlib import Path

DECLARATION = 'type sdcard_posix, sdcard_type, sdcard_posix_contextmount_type, fs_type, mlstrustedobject;'
MEMBERSHIP = 'typeattribute sdcard_posix sdcard_type, sdcard_posix_contextmount_type, fs_type, mlstrustedobject;'
GUARD = "ifdef(`emerald_stock_policy_abi'"


def guard_camera_property(root, check):
    path = root/'device/lineage/sepolicy/common/private/property_contexts'
    if not path.is_file():
        return
    source = path.read_text()
    marker = "ifdef(`emerald_stock_policy_abi', `', `"
    if marker in source:
        return
    lines = source.splitlines(keepends=True)
    matches = [i for i, line in enumerate(lines)
               if line.split()[:1] == ['vendor.camera.aux.packagelist']]
    if len(matches) != 1:
        raise ValueError('Unexpected Lineage camera property definitions; review manually')
    i = matches[0]
    fields = lines[i].split()
    # Lineage 24.0 moved this prefix to camera2_extensions_prop. Either
    # declaration conflicts with the prefix in the prebuilt OS3 vendor.
    if fields[1:] not in (['u:object_r:vendor_persist_camera_prop:s0'],
                          ['u:object_r:camera2_extensions_prop:s0']):
        raise ValueError('Unexpected Lineage camera property context; review manually')
    lines[i] = ("# OS3 vendor already owns this prefix; init rejects duplicate entries.\n"
                "ifdef(`emerald_stock_policy_abi', `', `\n"+lines[i].rstrip()+"\n')\n")
    if not check:
        path.write_text(''.join(lines), newline='\n')
    print('Lineage camera property guard '+('can be applied' if check else 'applied'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--aosp-root', type=Path, required=True)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    guard_camera_property(args.aosp_root.resolve(), args.check)
    path = args.aosp_root.resolve()/'device/lineage/sepolicy/common/private/file.te'
    if not path.is_file():
        print('No Lineage policy: no compatibility edit needed')
        return 0
    source = path.read_text()
    if GUARD in source and MEMBERSHIP in source and source.count(DECLARATION) == 1:
        print('Lineage sdcard_posix ABI guard is already applied')
        return 0
    if source.count(DECLARATION) != 1 or GUARD in source:
        print('Unexpected Lineage sdcard_posix definition; no files changed. Review policy manually.')
        return 1
    replacement = ("# emerald exports this type in its stock system_ext public policy ABI.\n"
                   "ifdef(`emerald_stock_policy_abi', `\n"+MEMBERSHIP+"\n', `\n"+DECLARATION+"\n')")
    if not args.check:
        path.write_text(source.replace(DECLARATION, replacement), newline='\n')
    print('Lineage ABI guard '+('can be applied' if args.check else 'applied; other products keep the original type'))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
