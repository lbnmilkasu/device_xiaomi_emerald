#!/usr/bin/env python3
"""Verify stock artifact integrity and module load-list closure, not Android boot."""
from pathlib import Path
import hashlib
import json
import struct
import sys
import xml.etree.ElementTree as ET
from vendor_blobs import verify as verify_vendor


def main():
    tree = Path(__file__).resolve().parents[4]
    device = tree/'device/xiaomi/emerald'
    manifest = json.loads((device/'stock-artifacts.json').read_text())
    errors = []
    for entry in manifest:
        p = tree/entry['path']
        if not p.is_file():
            errors.append(f'Missing: {entry["path"]}')
            continue
        with p.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        if p.stat().st_size != entry['size'] or digest != entry['sha256']:
            errors.append(f'Artifact changed: {entry["path"]}')
    k = tree/'device/xiaomi/emerald-kernel'
    for directory in sorted(k.glob('modules_*')):
        for loadfile in directory.glob('modules.load*'):
            for line in loadfile.read_text().splitlines():
                name = line.split('#', 1)[0].strip()
                if name and not (directory/name).is_file():
                    errors.append(f'{loadfile.name}: missing {directory.name}/{name}')
        dep = directory/'modules.dep'
        if dep.is_file():
            for line in dep.read_text().splitlines():
                for name in line.replace(':', ' ').split():
                    # Stock depmod files may use paths into other partitions.
                    # Report only local missing modules here; cross-partition
                    # dependency resolution requires Android's module loader.
                    if '/' not in name and not (directory/name).is_file():
                        errors.append(f'modules.dep: missing {directory.name}/{name}')
    verify_vendor(stock=False)
    for p in (tree/'vendor/xiaomi/emerald/proprietary/vendor/etc/vintf').rglob('*.xml'):
        ET.parse(p)
    ET.parse(device/'framework_compatibility_matrix.xml')
    with (k/'boot.img').open('rb') as f:
        header = f.read(4096)
    if header[:8] != b'ANDROID!' or struct.unpack_from('<I', header, 40)[0] != 4:
        errors.append('Stock boot image does not have the expected v4 header')
    if struct.unpack_from('<I', header, 12)[0] != 0:
        errors.append('OS3 boot image unexpectedly contains a generic ramdisk')
    if errors:
        print('\n'.join(errors))
        return 1
    print(f'PASS: {len(manifest)} artifact hashes; module load lists; XML syntax; boot header.')
    print('Android build, VINTF compatibility, SELinux integration and handset boot: NOT TESTED.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
