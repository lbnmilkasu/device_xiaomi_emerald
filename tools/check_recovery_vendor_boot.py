#!/usr/bin/env python3
"""Verify a source-built recovery ramdisk against the pinned OS3 boot stack.

Static checks only: these do not establish handset recovery/normal boot or OTA
slot-switching compatibility. No flashing, mounting or extracted code execution.
"""
import argparse
import gzip
import hashlib
import json
from pathlib import Path, PurePosixPath
import stat
import struct
import subprocess
import tempfile


def digest(data):
    return hashlib.sha256(data).hexdigest()


def vendor_boot(image):
    b = image.read_bytes()
    assert b[:8] == b'VNDRBOOT'
    version, page, kernel, ramdisk, size = struct.unpack_from('<5I', b, 8)
    assert version == 4 and page == 4096
    tags = struct.unpack_from('<I', b, 2076)[0]
    header, dtb_size, dtb_addr = struct.unpack_from('<IIQ', b, 2096)
    table_size, count, entry_size, bc_size = struct.unpack_from('<4I', b, 2112)
    assert header == 2128 and entry_size == 108 and table_size == count * entry_size
    align = lambda n: (n + page - 1) // page * page
    start = align(header)
    dtb_start = start + align(size)
    table = dtb_start + align(dtb_size)
    bc_start = table + align(table_size)
    fragments = []
    board_ids = []
    next_offset = 0
    for i in range(count):
        entry = table + i * entry_size
        length, offset, kind = struct.unpack_from('<3I', b, entry)
        assert offset == next_offset and offset + length <= size
        next_offset += length
        fragments.append((kind, b[entry+12:entry+44].split(b'\0')[0].decode(),
                          b[start+offset:start+offset+length]))
        board_ids.append(b[entry+44:entry+108].hex())
    assert next_offset == size and bc_start + bc_size <= len(b)
    return dict(addresses=[kernel, ramdisk, tags, dtb_addr], board_ids=board_ids,
                board_name=b[2080:2096].hex(),
                cmdline=b[28:2076].split(b'\0')[0].decode(),
                dtb=b[dtb_start:dtb_start+dtb_size],
                bootconfig=b[bc_start:bc_start+bc_size], fragments=fragments)


def entries(data, lz4, include_metadata=False):
    if data.startswith(b'\x1f\x8b'):
        data = gzip.decompress(data)
    elif data[:4] in (bytes.fromhex('02214c18'), bytes.fromhex('04224d18')):
        data = subprocess.run([str(lz4), '-d', '-c'], input=data,
                              capture_output=True, check=True).stdout
    result = {}
    pos = 0
    while pos + 110 <= len(data):
        assert data[pos:pos+6] in (b'070701', b'070702'), pos
        fields = [int(data[pos+6+i*8:pos+14+i*8], 16) for i in range(13)]
        mode, size, nsize = fields[1], fields[6], fields[11]
        name = data[pos+110:pos+110+nsize-1].decode()
        pos = (pos+110+nsize+3) & ~3
        body = data[pos:pos+size]
        assert len(body) == size
        pos = (pos+size+3) & ~3
        if name == 'TRAILER!!!':
            if not data[pos:].strip(b'\0'):
                break
            pos = data.find(b'070701', pos)
            assert pos >= 0
            continue
        path = PurePosixPath(name)
        assert not path.is_absolute() and '..' not in path.parts
        value = (mode, body)
        if include_metadata:
            # Archive inode numbering, mtimes and name encoding may change when
            # releasetools repacks. Preserve ownership, link count and devices.
            value += (tuple(fields[2:5]+fields[6:11]+fields[12:13]),)
        result[str(path)] = value
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--aosp-root', type=Path, default=Path.cwd())
    ap.add_argument('--report', type=Path, required=True)
    ap.add_argument('--vendor-boot', type=Path)
    args = ap.parse_args()
    root = args.aosp_root.resolve()
    device = root/'device/xiaomi/emerald'
    kernel = root/'device/xiaomi/emerald-kernel'
    out = root/'out/target/product/emerald'
    image = args.vendor_boot or out/'vendor_boot.img'
    actual = vendor_boot(image)
    original = vendor_boot(kernel/'vendor_boot.img')
    checks = []

    def check(name, ok, **extra):
        checks.append(dict(name=name, passed=bool(ok), **extra))
        print(name, 'PASS' if ok else 'FAIL', flush=True)

    check('os3-physical-addresses', actual['addresses'] == original['addresses'],
          addresses=actual['addresses'])
    check('os3-vendor-cmdline', actual['cmdline'] == original['cmdline'])
    check('os3-dtb', actual['dtb'] == original['dtb'])
    check('os3-bootconfig', actual['bootconfig'] == original['bootconfig'])
    check('os3-ramdisk-board-metadata', actual['board_ids'] == original['board_ids']
          and actual['board_name'] == original['board_name'])
    check('partition-size', image.stat().st_size == 67108864)
    check('rebuilt-vendor-boot', digest(image.read_bytes()) != digest((kernel/'vendor_boot.img').read_bytes()))
    combined = {}
    table = []
    unpacked = []
    for kind, name, payload in actual['fragments']:
        fragment_files = entries(payload, root/'out/host/linux-x86/bin/lz4')
        unpacked.append(fragment_files)
        combined.update(fragment_files)
        table.append(dict(type=kind, name=name, compressed_size=len(payload)))
    check('os3-ordered-platform-and-recovery-ramdisks',
          [(kind, name) for kind, name, _ in actual['fragments']]
          == [(kind, name) for kind, name, _ in original['fragments']]
          and all(payload.startswith(bytes.fromhex('02214c18'))
                  for _, _, payload in actual['fragments'])
          and all(unpacked), fragments=table)
    platform = unpacked[0] if unpacked else {}
    recovery_overlay = unpacked[1] if len(unpacked) > 1 else {}

    def body(path):
        return combined.get(path, (0, b''))[1]

    def elf64(path):
        b = body(path)
        return b[:5] == b'\x7fELF\x02' and struct.unpack_from('<H', b, 18)[0] == 183

    for binary in ['recovery', 'init', 'adbd', 'fastbootd', 'update_engine_sideload']:
        path = 'system/bin/'+binary
        staging = out/'recovery/root'/path
        check('rom-'+binary, elf64(path) and staging.is_file()
              and body(path) == staging.read_bytes(), sha256=digest(body(path)))
    check('recovery-preloader-map-binary', elf64('system/bin/emerald_create_pl_dev'))
    check('recovery-preloader-map-init', body('system/etc/init/create_pl_dev.rc')
          == (device/'recovery/create_pl_dev.rc').read_bytes())
    check('root-init-link', stat.S_ISLNK(combined.get('init', (0,))[0])
          and body('init') == b'/system/bin/init')
    normal_init = platform.get('init', (0, b''))
    check('platform-normal-first-stage-init', stat.S_ISREG(normal_init[0])
          and normal_init[1].startswith(b'\x7fELF\x02')
          and normal_init[1] == (out/'ramdisk/init').read_bytes())
    generic = entries((out/'ramdisk.img').read_bytes(), root/'out/host/linux-x86/bin/lz4')
    missing_generic = [name for name, value in generic.items()
                       if name not in platform
                       or stat.S_IFMT(platform[name][0]) != stat.S_IFMT(value[0])
                       or platform[name][1] != value[1]]
    check('platform-complete-generic-ramdisk', not missing_generic,
          missing_or_changed=missing_generic)
    check('platform-first-stage-mount-points',
          all(stat.S_ISDIR(platform.get(name, (0, b''))[0]) for name in
              ['dev', 'proc', 'sys', 'mnt', 'metadata', 'debug_ramdisk', 'second_stage_resources']))
    check('platform-does-not-select-recovery', 'system/bin/recovery' not in platform
          and 'init.recovery.mt6789.rc' not in platform)
    check('recovery-marker-is-conditional',
          'system/bin/recovery' in recovery_overlay)
    for file in sorted((kernel/'modules_ramdisk').glob('*.ko')):
        if file.is_file():
            check('os3-module-'+file.name,
                  platform.get('lib/modules/'+file.name, (0, b''))[1] == file.read_bytes())
    for name in ['modules.load', 'modules.load.recovery']:
        normalize = lambda data: [PurePosixPath(x.strip()).name for x in data.decode().splitlines() if x.strip()]
        expected = device/'recovery'/name if name == 'modules.load.recovery' else kernel/'modules_ramdisk'/name
        check('os3-'+name+'-order', normalize(platform.get('lib/modules/'+name, (0, b''))[1])
              == normalize(expected.read_bytes()))
    for name in ['modules.dep', 'modules.alias', 'modules.softdep']:
        check('generated-'+name, 'lib/modules/'+name in platform)
    fstab = (device/'recovery/fstab.mt6789').read_bytes()
    check('fstab-unix-line-endings', b'\r' not in fstab)
    check('recovery-init-unix-line-endings',
          all(b'\r' not in p.read_bytes() for p in (device/'recovery').glob('*.rc')))
    for path in ['first_stage_ramdisk/fstab.mt6789', 'system/etc/recovery.fstab']:
        check('fstab-'+path.replace('/', '-'), body(path) == fstab)
    check('platform-first-stage-fstab',
          platform.get('first_stage_ramdisk/fstab.mt6789', (0, b''))[1] == fstab)
    check('no-hyperos-overlay-fstab', b'mi_ext' not in fstab and b'/product/pangu/' not in fstab)
    check('recovery-fragment-usb-config',
          recovery_overlay.get('init.recovery.mt6789.rc', (0, b''))[1]
          == (device/'recovery/init.recovery.mt6789.rc').read_bytes())
    check('recovery-selinux-policy', bool(body('sepolicy')))
    with tempfile.TemporaryDirectory(prefix='emerald-recovery-policy-') as temp:
        policy = Path(temp) / 'sepolicy'
        policy.write_bytes(body('sepolicy'))
        domains = subprocess.check_output([
            str(root/'out/host/linux-x86/bin/sepolicy-analyze'),
            str(policy), 'permissive'], text=True).split()
        check('recovery-domain-matches-axion', 'recovery' in domains,
              permissive_domains=domains)
    # A running recovery process can still fall back to a stub UI when DRM
    # nodes retain device:s0. These labels must reach the recovery ramdisk.
    recovery_contexts = body('system_ext_file_contexts').decode()
    for pattern, label in [
        ('/dev/dri(/.*)?', 'graphics_device'),
        ('/dev/block/by-name/rescue', 'cache_block_device'),
        ('/dev/block/sdc64', 'cache_block_device'),
        ('/dev/block/sd[ab]', 'boot_block_device'),
        ('/dev/block/by-name/super', 'super_block_device'),
        ('/dev/block/sdc73', 'super_block_device'),
    ]:
        check('recovery-label-' + pattern.replace('/', '_'),
              any(line.split() == [pattern, 'u:object_r:' + label + ':s0']
                  for line in recovery_contexts.splitlines()))
    check('recovery-ota-keys', bool(body('system/etc/security/otacerts.zip')))
    check('no-miui-recovery-scripts', not any('miui.factoryreset' in p for p in combined))
    for p in ['system/bin/hw/android.hardware.boot-service.default_recovery',
              'system/bin/hw/android.hardware.health-service.example_recovery',
              'system/bin/hw/android.hardware.fastboot-service.example_recovery']:
        check('recovery-hal-'+PurePosixPath(p).name, elf64(p))
    stock = (kernel/'boot.img').read_bytes()
    built = (out/'boot.img').read_bytes()
    size = struct.unpack_from('<I', stock, 8)[0]
    check('os3-boot-kernel-unchanged', built[:8] == b'ANDROID!'
          and struct.unpack_from('<I', built, 8)[0] == size
          and stock[4096:4096+size] == built[4096:4096+size])
    result = dict(checks=checks, errors=[c['name'] for c in checks if not c['passed']],
                  vendor_boot_sha256=digest(image.read_bytes()),
                  handset_recovery_boot='NOT TESTED', handset_normal_boot='NOT TESTED',
                  adb_sideload_and_ab_slot_switching='NOT TESTED')
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(result, indent=2)+'\n')
    print('RECOVERY_VALIDATION_ERRORS', result['errors'], flush=True)
    return bool(result['errors'])


if __name__ == '__main__':
    raise SystemExit(main())
