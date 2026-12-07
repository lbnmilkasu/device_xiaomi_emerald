#!/usr/bin/env python3
"""Materialize a hash-checked, block-aligned firmware image for target-files."""
import argparse
import hashlib
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('partition')
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text())
    image = next(item for item in manifest['images']
                 if item['legacy_image'] == args.partition + '.img')
    source = args.manifest.parent / image['file']
    data = source.read_bytes()
    if len(data) != image['bytes'] or hashlib.sha256(data).hexdigest() != image['sha256']:
        raise SystemExit(f'OS3 firmware integrity check failed: {source.name}')
    if args.partition == 'preloader_raw' and not data.startswith(b'MMM\x01\x38\x00\x00\x00FILE_INFO'):
        raise SystemExit('Expected raw MediaTek preloader payload, without a storage header')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix('.tmp')
    with temporary.open('wb') as stream:
        stream.write(data)
        stream.write(bytes(-len(data) % 4096))
    temporary.replace(args.output)


if __name__ == '__main__':
    main()
