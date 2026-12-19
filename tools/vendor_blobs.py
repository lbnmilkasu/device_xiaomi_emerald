#!/usr/bin/env python3
"""Extract the OS3 vendor filesystem and stage editable files for Android Make."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import re
import shutil
import stat
import struct
import subprocess
import tempfile
import xml.etree.ElementTree as ET

from inspect_erofs_context import Erofs


DEVICE = Path(__file__).resolve().parents[1]
VENDOR = DEVICE.parents[2] / 'vendor/xiaomi/emerald'
META = VENDOR / 'filesystem'
BLOBS = VENDOR / 'proprietary'
FILE_LIST = DEVICE / 'proprietary-files.txt'
STOCK_IMAGE_SHA256 = '0f7e8f060547c24733006fdee3c0d12c07b712a60440b1c3218a13008f0d0199'


def source_name(name):
    # Both names exist on emerald. Keep a portable checkout on NTFS and APFS.
    if name == 'vendor/lib64/libmtkisp_metadata_V3.so':
        return name + '.case-sensitive'
    return name


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def write_lines(path, lines):
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')


def inodes(fs, name, nid):
    node = fs.inode(nid)
    yield name, nid, node
    if stat.S_ISDIR(node['mode']):
        for child, child_nid in fs.children(node):
            yield from inodes(fs, name + '/' + child, child_nid)


def owners(fs, node):
    fmt = '<II' if node['inode_bytes'] == 64 else '<HH'
    return struct.unpack(fmt, fs.image.read(node['offset'] + 24, struct.calcsize(fmt)))


def case_collisions(unpacked, names):
    # Linux can read both camera libraries straight from fsck.erofs output.
    # Only use dump.erofs --cat when the host merged the two paths.
    first = {}
    collisions = set()
    for name in names:
        key = name.casefold()
        path = unpacked / name.removeprefix('vendor/')
        if key in first and path.samefile(first[key]):
            collisions.add(key)
        first.setdefault(key, path)
    return collisions


def extract(image, dump_erofs, fsck_erofs):
    if digest(image) != STOCK_IMAGE_SHA256:
        raise ValueError('Expected the raw OS3.0.302.0.WNFMIXM vendor_a image')
    fs = Erofs(image)
    files, links, directories, config, contexts = [], [], [], [], []
    try:
        for name, nid, node in sorted(inodes(fs, 'vendor', fs.root)):
            mode = node['mode']
            uid, gid = owners(fs, node)
            attrs = fs.xattrs(node)
            if set(attrs) != {(6, b'selinux')}:
                raise ValueError(f'Unexpected inode attributes at {name}: {list(attrs)}')
            context = attrs[(6, b'selinux')].rstrip(b'\0').decode()
            contexts.append(f'/{re.escape(name)} {context}')
            config.append(f'{name} {uid} {gid} {stat.S_IMODE(mode):04o} capabilities=0x0')
            if name == 'vendor':
                # erofs-utils versions query the image root as either / or /vendor.
                contexts.append(f'/ {context}')
                config.append(config[-1].replace('vendor ', '/ ', 1))
            if stat.S_ISREG(mode):
                files.append((name, nid, node['size']))
            elif stat.S_ISLNK(mode):
                links.append(name + '\t' + fs.data(node).decode())
            elif stat.S_ISDIR(mode):
                directories.append(name)
            else:
                raise ValueError(f'Unsupported inode type at {name}')
    finally:
        fs.image.stream.close()

    def unpack(entry):
        name, nid, size = entry
        dest = BLOBS / source_name(name)
        dest.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as tmp:
            scratch = Path(tmp.name)
        try:
            with scratch.open('wb') as out:
                if name.casefold() in collisions:
                    subprocess.run([dump_erofs, '--cat', f'--nid={nid}', str(image)], stdout=out, check=True)
                else:
                    with (unpacked / name.removeprefix('vendor/')).open('rb') as source:
                        shutil.copyfileobj(source, out)
            if scratch.stat().st_size != size:
                raise ValueError(f'Incomplete extraction: {name}')
            checksum = digest(scratch)
            scratch.replace(dest)
            return f'{checksum}  {name}'
        finally:
            scratch.unlink(missing_ok=True)

    with tempfile.TemporaryDirectory() as temp:
        unpacked = Path(temp) / 'vendor'
        subprocess.run([fsck_erofs, '--no-preserve', '--overwrite', f'--extract={unpacked.as_posix()}',
                        image.resolve().as_posix()], check=True)
        collisions = case_collisions(unpacked, (name for name, _, _ in files))
        with ThreadPoolExecutor(max_workers=4) as pool:
            checksums = list(pool.map(unpack, files))
    META.mkdir(exist_ok=True)
    write_lines(FILE_LIST, [name for name, _, _ in files])
    write_lines(META / 'stock-sha256.txt', checksums)
    write_lines(META / 'symlinks.tsv', links)
    write_lines(META / 'directories.txt', directories)
    write_lines(META / 'vendor_filesystem_config.txt', config)
    write_lines(META / 'emerald_vendor_file_contexts', contexts)
    print(f'Extracted {len(files)} regular files, {len(links)} symbolic links and {len(directories)} directories.')


def inventory():
    def lines(path):
        return path.read_text(encoding='utf-8').splitlines()

    files = lines(FILE_LIST)
    dirs = lines(META / 'directories.txt')
    links = dict(s.split('\t', 1) for s in lines(META / 'symlinks.tsv'))
    modes = {s.split()[0]: int(s.split()[3], 8) for s in lines(META / 'vendor_filesystem_config.txt')
             if not s.startswith('/ ')}
    entries = files + dirs + list(links)
    if (len(entries) != len(set(entries)) or set(entries) != modes.keys()
            or any(n != 'vendor' and not n.startswith('vendor/') for n in entries)
            or any(not all(part not in ('', '.', '..') for part in n.split('/')) for n in entries)):
        raise ValueError('Inconsistent vendor paths or filesystem metadata')
    dir_set = set(dirs)
    if any(n.rpartition('/')[0] not in dir_set for n in entries if n != 'vendor'):
        raise ValueError('Every entry must have a declared directory as its parent')
    return files, dirs, links, modes


def verify_manifest(vendor):
    # Validate the actual OS3 manifest, including the copy going into the OTA.
    manifest = ET.parse(vendor / 'etc/vintf/manifest.xml').getroot()
    policy = (vendor / 'etc/selinux/plat_sepolicy_vers.txt').read_text().strip()
    if (manifest.tag != 'manifest' or manifest.get('type') != 'device'
            or not policy or manifest.findtext('sepolicy/version') != policy):
        raise ValueError(f'Vendor manifest and SELinux policy version disagree: {policy}')


def verify(stock):
    verify_manifest(BLOBS / 'vendor')
    files, dirs, links, _ = inventory()
    hashes = dict(s.split('  ', 1)[::-1] for s in (META / 'stock-sha256.txt').read_text().splitlines()) if stock else {}
    for name in files:
        src = BLOBS / source_name(name)
        if not src.is_file() or (stock and digest(src) != hashes.get(name)):
            raise ValueError(f'Missing or changed vendor input: {name}')
    print(f'Verified {len(files)} vendor inputs, {len(links)} links and {len(dirs)} directories.')


def check_image(image, fsck_erofs, dump_erofs):
    """Compare a built raw EROFS filesystem with the current editable tree."""
    files, dirs, links, modes = inventory()
    expected_types = {p: stat.S_IFREG for p in files}
    expected_types.update(dict.fromkeys(dirs, stat.S_IFDIR))
    expected_types.update(dict.fromkeys(links, stat.S_IFLNK))
    config = {r[0]: tuple(map(int, r[1:3])) for r in
              (s.split() for s in (META / 'vendor_filesystem_config.txt').read_text().splitlines())}
    contexts = dict(s.split() for s in (META / 'emerald_vendor_file_contexts').read_text().splitlines())
    fs = Erofs(image)
    seen = set()
    try:
        for name, _, node in inodes(fs, 'vendor', fs.root):
            seen.add(name)
            attrs = fs.xattrs(node)
            label = attrs.get((6, b'selinux'), b'').rstrip(b'\0').decode()
            if (node['mode'] != (expected_types.get(name, 0) | modes.get(name, 0))
                    or owners(fs, node) != config.get(name)
                    or set(attrs) != {(6, b'selinux')}
                    or label != contexts.get('/' + re.escape(name))):
                raise ValueError(f'Inode type, permissions, ownership or xattrs differ: {name}')
            if name in links and fs.data(node).decode() != links[name]:
                raise ValueError(f'Wrong symlink target: {name}')
    finally:
        fs.image.stream.close()
    if seen != set(modes):
        raise ValueError(f'Missing vendor entries: {sorted(set(modes) - seen)}')
    with tempfile.TemporaryDirectory() as tmp:
        unpacked = Path(tmp) / 'vendor'
        subprocess.run([fsck_erofs, '--no-preserve', '--overwrite', f'--extract={unpacked.as_posix()}',
                        image.resolve().as_posix()], check=True)
        collisions = case_collisions(unpacked, files)
        for name in files:
            if name.casefold() in collisions:
                content = subprocess.check_output([dump_erofs, '--cat', '--path=/' + name[7:], str(image)])
                actual = hashlib.sha256(content).hexdigest()
            else:
                actual = digest(unpacked / name[7:])
            if digest(BLOBS / source_name(name)) != actual:
                raise ValueError(f'Content differs: {name}')
    print(f'PASS: {len(seen)} paths with expected metadata, {len(files)} file hashes and {len(links)} symlinks.')


def stage(output, android_vendor):
    files, dirs, links, modes = inventory()
    if output.name != 'vendor' or output.is_symlink():
        raise ValueError(f'Expected an isolated vendor staging directory: {output}')
    android_installed = set((META / 'android-installed.txt').read_text().splitlines())
    # Use a new build-owned directory. A retry cannot pick up obsolete blobs.
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        root = Path(tmp)
        for name in dirs:
            (root / name).mkdir()
        for name in files:
            if name in android_installed:
                source = android_vendor / name.removeprefix('vendor/')
            else:
                source = BLOBS / source_name(name)
            shutil.copyfile(source, root / name)
            (root / name).chmod(modes[name])
        verify_manifest(root / 'vendor')
        for name, target in links.items():
            (root / name).symlink_to(target)
        for name in reversed(dirs):
            (root / name).chmod(modes[name])
        if output.exists():
            if not (output.parent / '.emerald-vendor-stage').is_file():
                raise ValueError(f'Output is not a previous emerald staging directory: {output}')
            shutil.rmtree(output)
        (output.parent / '.emerald-vendor-stage').touch()
        (root / 'vendor').rename(output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    extraction = commands.add_parser('extract')
    extraction.add_argument('image', type=Path)
    extraction.add_argument('--dump-erofs', default='dump.erofs')
    extraction.add_argument('--fsck-erofs', default='fsck.erofs')
    checking = commands.add_parser('verify')
    checking.add_argument('--stock', action='store_true')
    comparison = commands.add_parser('check-image', help='check a raw (unsparsed) built vendor.img')
    comparison.add_argument('image', type=Path)
    comparison.add_argument('--fsck-erofs', default='fsck.erofs')
    comparison.add_argument('--dump-erofs', default='dump.erofs')
    staging = commands.add_parser('stage')
    staging.add_argument('output', type=Path)
    staging.add_argument('--android-vendor', type=Path, required=True)
    args = parser.parse_args()
    if args.command == 'extract':
        extract(args.image, args.dump_erofs, args.fsck_erofs)
    elif args.command == 'verify':
        verify(args.stock)
    elif args.command == 'check-image':
        check_image(args.image, args.fsck_erofs, args.dump_erofs)
    else:
        stage(args.output, args.android_vendor)
