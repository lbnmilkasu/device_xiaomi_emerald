#!/usr/bin/env python3
"""Check built AOSP against the actual pinned stock vendor inputs on Linux.

Outputs diagnostic files only. Does not install a policy, modify images, flash
a device, or turn off neverallow/VINTF checks.
"""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from audit_runtime import elf_info

DEVICE = Path(__file__).resolve().parents[1]
TREE = DEVICE.parents[2]
VENDOR = TREE/'vendor/xiaomi/emerald'
KERNEL = TREE/'device/xiaomi/emerald-kernel'


def app_abi_configuration(properties):
    """Mirror init's property_initialize_ro_cpu_abilist source selection."""
    if properties.get('ro.product.cpu.abilist', ''):
        return {'all': properties['ro.product.cpu.abilist'],
                'abi32': properties.get('ro.product.cpu.abilist32', ''),
                'abi64': properties.get('ro.product.cpu.abilist64', ''), 'source': 'explicit'}
    for source in ('product', 'odm', 'vendor', 'system'):
        abi32 = properties.get(f'ro.{source}.product.cpu.abilist32', '')
        abi64 = properties.get(f'ro.{source}.product.cpu.abilist64', '')
        if abi32 or abi64:
            return {'all': ','.join(x for x in (abi64, abi32) if x),
                    'abi32': abi32, 'abi64': abi64, 'source': source}
    return {'all': '', 'abi32': '', 'abi64': '', 'source': 'missing'}


def zygote_configuration(product, vendor_properties):
    """Check init's final selector against the installed zygote init file.

    Stock vendor properties are used rather than the empty rebuilt vendor tree.
    The order follows PropertyLoadBootDefaults: product overrides vendor.
    """
    properties = {}
    sources = [product/'system/etc/prop.default', product/'system/build.prop',
               product/'system_ext/etc/build.prop', vendor_properties,
               product/'product/etc/build.prop']
    for path in sources:
        if path.is_file():
            for line in path.read_text(errors='replace').splitlines():
                if line and not line.startswith('#') and '=' in line:
                    key, value = line.split('=', 1)
                    properties[key.strip()] = value.strip()
    selector = properties.get('ro.zygote', '')
    script = product/'system/etc/init/hw'/f'init.{selector}.rc'
    result = {'name': 'zygote-init-configuration', 'selector': selector,
              'script': str(script), 'returncode': 1}
    if not selector or not script.is_file():
        result['error'] = 'ro.zygote selects an init script not present in system.img'
        return result
    binaries = re.findall(r'^service\s+zygote(?:_secondary)?\s+(\S+)', script.read_text(), re.M)
    missing = [binary for binary in binaries if not (product/binary.lstrip('/')).is_file()]
    result.update(returncode=int(bool(missing) or not binaries), missing_binaries=missing)
    abis = app_abi_configuration(properties)
    result['app_abis'] = abis
    if selector == 'zygote64' and (not abis['abi64'] or abis['all'] != abis['abi64'] or abis['abi32']):
        result.update(returncode=1, error='Single 64-bit zygote has inconsistent app ABIs; system_server may wait for absent zygote_secondary')
    return result


def property_context_collisions(product, vendor_contexts):
    sources = [product/'system/etc/selinux/plat_property_contexts',
               product/'system_ext/etc/selinux/system_ext_property_contexts',
               product/'product/etc/selinux/product_property_contexts', vendor_contexts]
    seen, duplicates = {}, []
    missing = [str(path) for path in sources if not path.is_file()]
    for path in sources:
        if not path.is_file():
            continue
        for number, line in enumerate(path.read_text().splitlines(), 1):
            fields = line.split('#', 1)[0].split()
            if len(fields) < 2:
                continue
            match = fields[2] if len(fields) > 2 and fields[2] in ('exact', 'prefix') else 'prefix'
            key = (fields[0], match)
            location = f'{path}:{number}'
            if key in seen:
                duplicates.append({'property': key[0], 'match': match,
                                   'first': seen[key], 'second': location})
            else:
                seen[key] = location
    return {'name': 'property-context-collisions', 'returncode': int(bool(duplicates or missing)),
            'duplicates': duplicates, 'missing_inputs': missing}




def policy_command(product, host, report):
    version = (VENDOR/'sepolicy/plat_sepolicy_vers.txt').read_text().strip()
    files = [product/'system/etc/selinux/plat_sepolicy.cil',
             product/f'system/etc/selinux/mapping/{version}.cil',
             product/'system_ext/etc/selinux/system_ext_sepolicy.cil',
             product/f'system_ext/etc/selinux/mapping/{version}.cil']
    missing = [str(p) for p in files if not p.is_file()]
    if missing:
        raise FileNotFoundError('Build the platform policy/mappings first: '+', '.join(missing))
    optional = [product/f'system/etc/selinux/mapping/{version}.compat.cil',
                product/f'system_ext/etc/selinux/mapping/{version}.compat.cil',
                product/'product/etc/selinux/product_sepolicy.cil',
                product/f'product/etc/selinux/mapping/{version}.cil']
    files.extend(p for p in optional if p.is_file())
    files.extend([VENDOR/'sepolicy/plat_pub_versioned.cil', VENDOR/'sepolicy/vendor_sepolicy.cil'])
    genfs_version = (VENDOR/'sepolicy/genfs_labels_version.txt').read_text().strip()
    genfs = product/f'system/etc/selinux/plat_sepolicy_genfs_{genfs_version}.cil'
    if genfs.is_file():
        files.append(genfs)
    # Unlike init's runtime compilation, deliberately do not pass -N. This gate
    # must evaluate stock vendor rules against AOSP's neverallow assertions.
    return [str(host/'secilc'), '-m', '-M', 'true', '-G', '-c', '30',
            *map(str, files), '-o', str(report/'merged-stock-vendor.policy'), '-f', os.devnull]


def library_providers(product, apex):
    result = set()
    for root in [product/'system', product/'system_ext', product/'product', apex]:
        if not root.is_dir():
            continue
        for directory in root.rglob('*'):
            if not directory.is_dir() or directory.name not in ('lib', 'lib64'):
                continue
            # Runtime's real libc/libdl/libm providers live in lib*/bionic,
            # and early-init copies live in lib*/bootstrap. Absolute /apex
            # symlinks in an offline product-out are not host-resolvable.
            for p in directory.rglob('*.so'):
                if not p.is_file():
                    continue
                try:
                    info = elf_info(p)
                except (OSError, ValueError, KeyError, StopIteration):
                    continue
                if info:
                    result.add((info['bits'], p.name))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--product-out', type=Path, required=True)
    parser.add_argument('--host-bin', type=Path, required=True)
    parser.add_argument('--report-dir', type=Path)
    parser.add_argument('--build-variant', choices=('user', 'userdebug', 'eng'), default='userdebug')
    args = parser.parse_args()
    product, host = args.product_out.resolve(), args.host_bin.resolve()
    report = (args.report_dir or product/'emerald-validation').resolve()
    report.mkdir(parents=True, exist_ok=True)
    checks = []
    checks.append(zygote_configuration(product, VENDOR/'validation/vendor-build.prop'))
    checks.append(property_context_collisions(product, VENDOR/'sepolicy/vendor_property_contexts'))

    def run(name, command):
        print('Checking', name, flush=True)
        try:
            proc = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            output, code = proc.stdout, proc.returncode
        except OSError as exc:
            output, code = str(exc), 127
        (report/f'{name}.log').write_text(output)
        checks.append({'name': name, 'returncode': code, 'command': command})
        return code == 0

    try:
        command = policy_command(product, host, report)
    except FileNotFoundError as exc:
        checks.append({'name': 'selinux-inputs', 'returncode': 1, 'error': str(exc)})
    else:
        if run('selinux-with-stock-vendor-neverallows', command):
            if run('permissive-domains', [str(host/'sepolicy-analyze'), str(report/'merged-stock-vendor.policy'), 'permissive']):
                domains = set((report/'permissive-domains.log').read_text().split())
                # AOSP itself declares su permissive on userdebug/eng; this
                # product adds no permissive domains and allows none in user.
                expected = {'su'} if args.build_variant in ('userdebug', 'eng') else set()
                unexpected = sorted(domains-expected)
                checks.append({'name': 'unexpected-permissive-domains', 'returncode': int(bool(unexpected)),
                               'unexpected': unexpected, 'aosp_debug_su_present': 'su' in domains})
    with tempfile.TemporaryDirectory(prefix='stock-vendor-', dir=report) as temp:
        temp = Path(temp)
        vendor = temp/'vendor'
        (vendor/'etc').mkdir(parents=True)
        shutil.copytree(VENDOR/'vintf', vendor/'etc/vintf')
        shutil.copytree(VENDOR/'validation/apex', vendor/'apex')
        shutil.copy2(VENDOR/'validation/vendor-build.prop', vendor/'build.prop')
        odm, apex = temp/'odm', temp/'apex'
        odm.mkdir()
        apex.mkdir()
        activated = run('activate-built-and-stock-apexes', [str(host/'apexd_host'),
            '--system_path', str(product/'system'), '--system_ext_path', str(product/'system_ext'),
            '--product_path', str(product/'product'), '--vendor_path', str(vendor),
            '--odm_path', str(odm), '--apex_path', str(apex)])
        if activated:
            kernel_version = report/'kernel-version.txt'
            kernel_version.write_text('6.12.30-android16-5-g6e872b4863d6-ab13847919-4k\n')
            command = [str(host/'checkvintf'), '--check-compat',
                '--kernel', f'{kernel_version}:{KERNEL/"stock.config"}',
                '--property', 'ro.product.first_api_level=33',
                '--property', 'ro.boot.product.hardware.sku=', '--property', 'ro.boot.product.vendor.sku=']
            for virtual, real in [('system', product/'system'), ('system_ext', product/'system_ext'),
                                  ('product', product/'product'), ('vendor', vendor), ('odm', odm), ('apex', apex)]:
                command.extend(['--dirmap', f'/{virtual}:{real}'])
            run('vintf-with-stock-vendor-and-apexes', command)
            required = json.loads((DEVICE/'stock-runtime-requirements.json').read_text())
            providers = library_providers(product, apex)
            missing = [row for row in required['external_libraries'] if (row['bits'], row['needed']) not in providers]
            (report/'missing-platform-library-providers.json').write_text(json.dumps(missing, indent=2)+'\n')
            checks.append({'name': 'platform-library-providers-both-abis', 'returncode': int(bool(missing)),
                           'missing': len(missing), 'namespace_abi_runtime': 'NOT TESTED'})
    (report/'results.json').write_text(json.dumps(checks, indent=2)+'\n')
    failed = [check['name'] for check in checks if check['returncode']]
    if failed:
        print('FAILED:', ', '.join(failed))
        print('Logs:', report)
        return 1
    print('PASS: stock vendor SELinux/neverallows, VINTF/APEX metadata and library provider inventory.')
    print('Handset boot, actual linker namespaces, services and hardware behavior remain untested.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
