#!/usr/bin/env python3
"""Refresh the emerald device, kernel and vendor inputs from OS3 firmware.

Requires Python 3.11+ and lz4. Does not generate OS2 proprietary blob modules.
Use an empty destination tree when adapting this script to another firmware.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

DEVICE = Path(__file__).resolve().parent
sys.path.insert(0, str(DEVICE/'tools'))
from inspect_boot import inspect
from vendor_blobs import extract as extract_vendor


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--images', type=Path, required=True, help='Stock fastboot images directory')
    parser.add_argument('--partitions', type=Path, required=True, help='Unpacked super partition images (*_a.img)')
    parser.add_argument('--dump', type=Path, required=True, help='EROFS extraction directory containing vendor_a etc.')
    parser.add_argument('--dump-erofs', default='dump.erofs')
    parser.add_argument('--fsck-erofs', default='fsck.erofs')
    args = parser.parse_args()
    images, partitions, dump = (x.resolve() for x in (args.images, args.partitions, args.dump))
    fingerprint = 'Redmi/miodm_emerald/emerald:16/BP2A.250605.031.A3/OS3.0.302.0.WNFMIXM:user/release-keys'
    if f'ro.vendor.build.fingerprint={fingerprint}' not in (dump/'vendor_a/build.prop').read_text():
        parser.error('Vendor dump is not the pinned emerald OS3.0.302.0.WNFMIXM firmware')
    tree = DEVICE.parents[2]
    kernel = tree/'device/xiaomi/emerald-kernel'
    # Validate every pinned input before modifying any output.
    pinned = json.loads((DEVICE/'stock-artifacts.json').read_text())
    by_path = {entry['path']: entry for entry in pinned}
    for name in ['boot.img', 'vendor_boot.img', 'dtbo.img']:
        source = images/name
        with source.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        if digest != by_path[f'device/xiaomi/emerald-kernel/{name}']['sha256']:
            parser.error(f'{name} does not match pinned OS3 firmware')
    dlkm_files = []
    for part in ('vendor_dlkm', 'system_dlkm'):
        destination = kernel/f'modules_{part}'
        prefix = destination.relative_to(tree).as_posix() + '/'
        for entry in pinned:
            if entry['path'].startswith(prefix):
                source = dump/f'{part}_a/lib/modules'/entry['path'].removeprefix(prefix)
                with source.open('rb') as stream:
                    if hashlib.file_digest(stream, 'sha256').hexdigest() != entry['sha256']:
                        parser.error(f'{source} does not match pinned OS3 firmware')
                dlkm_files.append((source, tree/entry['path']))
    extract_vendor(partitions/'vendor_a.img', args.dump_erofs, args.fsck_erofs)
    subprocess.run([sys.executable, str(DEVICE/'setup-makefiles.py')], check=True)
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
    for source, target in dlkm_files:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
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
