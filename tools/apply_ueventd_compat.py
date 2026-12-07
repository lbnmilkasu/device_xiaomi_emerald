#!/usr/bin/env python3
"""Import the device's display uevent rules from the modern system ueventd rc."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument('android_root', nargs='?', default='.')
args = parser.parse_args()
path = Path(args.android_root) / 'system/core/rootdir/ueventd.rc'
source = path.read_text()
rule = 'import /system/etc/ueventd.emerald.rc'
if rule in source.splitlines():
    print('Emerald ueventd import already present')
else:
    anchor = 'import /vendor/etc/ueventd.rc'
    if source.splitlines().count(anchor) != 1:
        raise SystemExit('Unexpected system ueventd configuration; review before patching')
    source = source.replace(anchor, anchor + '\n' + rule, 1)
    path.write_text(source, encoding='utf-8', newline='\n')
    print('Added emerald display ueventd import')
