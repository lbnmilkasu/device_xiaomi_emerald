#!/usr/bin/env python3
"""Refresh the pinned OS3 stock-image tree from an already extracted ROM.

Requires Python 3.11+ and lz4. Does not generate OS2 proprietary blob modules.
Use an empty destination tree when adapting this script to another firmware.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile

DEVICE = Path(__file__).resolve().parent
sys.path.insert(0, str(DEVICE/'tools'))
from inspect_boot import inspect


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--images', type=Path, required=True, help='Stock fastboot images directory')
    parser.add_argument('--partitions', type=Path, required=True, help='Unpacked super partition images (*_a.img)')
    parser.add_argument('--dump', type=Path, required=True, help='EROFS extraction directory containing vendor_a etc.')
    args = parser.parse_args()
    images, partitions, dump = (x.resolve() for x in (args.images, args.partitions, args.dump))
    fingerprint = 'Redmi/miodm_emerald/emerald:16/BP2A.250605.031.A3/OS3.0.302.0.WNFMIXM:user/release-keys'
    if f'ro.vendor.build.fingerprint={fingerprint}' not in (dump/'vendor_a/build.prop').read_text():
        parser.error('Vendor dump is not the pinned emerald OS3.0.302.0.WNFMIXM firmware')
    tree = DEVICE.parents[2]
    kernel = tree/'device/xiaomi/emerald-kernel'
    vendor = tree/'vendor/xiaomi/emerald'
    # Validate every pinned input before modifying any output.
    pinned = json.loads((DEVICE/'stock-artifacts.json').read_text())
    by_path = {entry['path']: entry for entry in pinned}
    for name in ['boot.img', 'vendor_boot.img', 'dtbo.img']:
        source = images/name
        with source.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        if digest != by_path[f'device/xiaomi/emerald-kernel/{name}']['sha256']:
            parser.error(f'{name} does not match pinned OS3 firmware')
    for part in ['vendor', 'vendor_dlkm', 'system_dlkm', 'odm_dlkm']:
        source = partitions/f'{part}_a.img'
        with source.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        if digest != by_path[f'vendor/xiaomi/emerald/prebuilt/{part}.img']['sha256']:
            parser.error(f'{part}_a.img does not match pinned OS3 firmware')
    with tempfile.TemporaryDirectory(prefix='emerald-stock-') as temp:
        output = Path(temp)
        info = inspect(images, output)
        assert '6.12.30-android16-5-g6e872b4863d6-ab13847919-4k' in info['linux_banner']
        for name in ['boot.img', 'vendor_boot.img', 'dtbo.img']:
            shutil.copy2(images/name, kernel/name)
        for source, target in [('kernel', 'Image.lz4'), ('Image', 'Image'),
                               ('dtb.img', 'dtb.img'), ('kernel.config', 'stock.config')]:
            shutil.copy2(output/source, kernel/target)
        shutil.copytree(output/'vendor_ramdisk00/lib/modules', kernel/'modules_ramdisk', dirs_exist_ok=True)
    for part in ['vendor', 'vendor_dlkm', 'system_dlkm', 'odm_dlkm']:
        shutil.copy2(partitions/f'{part}_a.img', vendor/'prebuilt'/f'{part}.img')
        modules = dump/f'{part}_a/lib/modules'
        if modules.is_dir():
            shutil.copytree(modules, kernel/f'modules_{part}', dirs_exist_ok=True)
    for dirname in ['vintf', 'selinux']:
        dest = vendor/('sepolicy' if dirname == 'selinux' else dirname)
        shutil.copytree(dump/'vendor_a/etc'/dirname, dest, dirs_exist_ok=True)
    shutil.copytree(dump/'vendor_a/apex', vendor/'validation/apex', dirs_exist_ok=True)
    shutil.copy2(dump/'vendor_a/build.prop', vendor/'validation/vendor-build.prop')
    policy = DEVICE/'sepolicy/stock-inputs'
    for source, name in [
        (dump/'system_a/system/etc/selinux/plat_sepolicy.cil', 'plat.cil'),
        (dump/'system_a/system/etc/selinux/mapping/202504.cil', 'plat-mapping.cil'),
        (dump/'system_ext_a/etc/selinux/system_ext_sepolicy.cil', 'system_ext.cil'),
        (dump/'system_ext_a/etc/selinux/mapping/202504.cil', 'mapping.cil'),
        (dump/'vendor_a/etc/selinux/vendor_sepolicy.cil', 'vendor.cil'),
        (dump/'vendor_a/etc/selinux/plat_pub_versioned.cil', 'vendor-public.cil'),
    ]:
        shutil.copy2(source, policy/name)
    for name in ['file_contexts', 'property_contexts', 'service_contexts', 'hwservice_contexts']:
        shutil.copy2(dump/f'system_ext_a/etc/selinux/system_ext_{name}', policy/f'system_ext_{name}')
    print('Pinned OS3 artifacts restored. Run tools/verify_stock.py next.')


if __name__ == '__main__':
    main()
