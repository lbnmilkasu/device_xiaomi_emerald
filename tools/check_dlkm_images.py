#!/usr/bin/env python3
"""Check the kernel module payload and load order in emerald's DLKM outputs."""
import argparse
from pathlib import Path, PurePosixPath
import subprocess
import tempfile

from vendor_blobs import DEVICE, digest


KERNEL = DEVICE.parent / 'emerald-kernel'
PARTITIONS = ('system_dlkm', 'vendor_dlkm', 'odm_dlkm')


def check_images(product_out, fsck_erofs, simg2img):
    with tempfile.TemporaryDirectory(prefix='emerald-dlkm-') as tmp:
        root = Path(tmp)
        for part in PARTITIONS:
            image = product_out / f'{part}.img'
            with image.open('rb') as stream:
                sparse = stream.read(4) == bytes.fromhex('3aff26ed')
            if sparse:
                raw = root / image.name
                subprocess.run([simg2img, str(image), str(raw)], check=True)
                image = raw
            subprocess.run([fsck_erofs, '--no-preserve', f'--extract={(root / part).as_posix()}',
                            image.resolve().as_posix()], check=True)

        for part in PARTITIONS:
            mounted = root / part
            if not (mounted / 'etc/build.prop').is_file():
                raise ValueError(f'{part}: missing partition properties')
            source = KERNEL / f'modules_{part}'
            expected = {f'lib/modules/{f.name}': f for f in source.glob('*.ko')}
            if part != 'odm_dlkm' and not expected:
                raise ValueError(f'{part}: missing kernel inputs in {source}')
            installed = {f.relative_to(mounted).as_posix() for f in mounted.rglob('*.ko')}
            if installed != expected.keys():
                raise ValueError(f'{part}: unexpected or missing modules: {sorted(installed ^ expected.keys())}')
            for name, path in expected.items():
                if digest(mounted / name) != digest(path):
                    raise ValueError(f'{part}: module differs from kernel input: {name}')
            if expected:
                directory = mounted / 'lib/modules'
                order = (directory / 'modules.load').read_text().splitlines()
                if order != (source / 'modules.load').read_text().splitlines():
                    raise ValueError(f'{part}: modules.load order differs from OS3')
                if any(f'lib/modules/{name}' not in expected for name in order):
                    raise ValueError(f'{part}: modules.load references a missing module')
                for name in ('modules.dep', 'modules.alias', 'modules.softdep'):
                    if not (directory / name).is_file():
                        raise ValueError(f'{part}: missing {name}')
                indexed = set()
                for line in (directory / 'modules.dep').read_text().splitlines():
                    module, dependencies = line.split(':', 1)
                    for entry in [module, *dependencies.split()]:
                        p = PurePosixPath(entry)
                        # Android depmod can address the same files via /vendor or /system.
                        if len(p.parts) != 5 or p.parts[0] != '/' or p.parts[2:4] != ('lib', 'modules'):
                            raise ValueError(f'{part}: invalid module path in modules.dep: {entry}')
                        owner = {'system': 'system_dlkm', 'vendor': 'vendor_dlkm'}.get(p.parts[1], p.parts[1])
                        if owner not in PARTITIONS or not (root / owner / 'lib/modules' / p.name).is_file():
                            raise ValueError(f'{part}: unresolved dependency: {entry}')
                        if entry == module and owner == part:
                            indexed.add('lib/modules/' + p.name)
                # Some OS3 vendor modules are shipped without an index entry.
                required = {PurePosixPath(line.split(':', 1)[0]).name
                            for line in (source / 'modules.dep').read_text().splitlines()}
                missing = {'lib/modules/' + name for name in required.union(order)} - indexed
                if missing:
                    raise ValueError(f'{part}: missing modules.dep entries: {sorted(missing)}')
            print(f'{part}: verified {len(installed)} modules')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('product_out', type=Path)
    parser.add_argument('--fsck-erofs', default='fsck.erofs')
    parser.add_argument('--simg2img', default='simg2img')
    args = parser.parse_args()
    check_images(args.product_out, args.fsck_erofs, args.simg2img)
