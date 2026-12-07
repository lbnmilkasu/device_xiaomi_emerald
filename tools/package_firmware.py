#!/usr/bin/env python3
"""Package the stock OS3 firmware that accompanies the emerald ROM."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output_dir', type=Path)
    args = parser.parse_args()
    firmware_dir = Path(__file__).resolve().parents[1] / 'firmware'
    manifest_file = firmware_dir / 'manifest.json'
    manifest = json.loads(manifest_file.read_text())
    archive = args.output_dir / f"{manifest['device']}-firmware-{manifest['firmware']}.zip"
    files = []
    for image in manifest['images']:
        source = firmware_dir / image['file']
        with source.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        if source.stat().st_size != image['bytes'] or digest != image['sha256']:
            raise SystemExit(f'OS3 firmware integrity check failed: {source.name}')
        files.append(source)

    archive.parent.mkdir(parents=True, exist_ok=True)
    staging = archive.with_suffix('.tmp')
    try:
        with zipfile.ZipFile(staging, 'w', compression=zipfile.ZIP_DEFLATED) as output:
            for source in [*files, manifest_file, firmware_dir / 'README.md']:
                output.write(source, source.name)
        staging.replace(archive)
    finally:
        staging.unlink(missing_ok=True)
    print(f'Firmware archive: {archive} ({len(files)} OS3 images)')


if __name__ == '__main__':
    main()
