#!/usr/bin/env python3
"""Inventory ELF dependencies and init services in an extracted stock ROM.

This is a provider inventory, not an Android linker-namespace/ABI compatibility
test. Paths in a report do not by themselves make a dependency loadable.
"""
import argparse
import collections
import json
from pathlib import Path
import re
import struct


def elf_info(path):
    with path.open('rb') as f:
        data = f.read()
    if data[:4] != b'\x7fELF':
        return None
    bits = {1: 32, 2: 64}[data[4]]
    endian = {1: '<', 2: '>'}[data[5]]
    if bits == 64:
        phoff = struct.unpack_from(endian+'Q', data, 32)[0]
        entsize, count = struct.unpack_from(endian+'HH', data, 54)
        fmt, dyn_fmt = endian+'IIQQQQQQ', endian+'qQ'
    else:
        phoff = struct.unpack_from(endian+'I', data, 28)[0]
        entsize, count = struct.unpack_from(endian+'HH', data, 42)
        fmt, dyn_fmt = endian+'IIIIIIII', endian+'iI'
    loads, dynamic, interpreter = [], None, None
    for i in range(count):
        ph = struct.unpack_from(fmt, data, phoff+i*entsize)
        typ = ph[0]
        off, va, size = (ph[2], ph[3], ph[5]) if bits == 64 else (ph[1], ph[2], ph[4])
        if typ == 1:
            loads.append((va, off, size))
        elif typ == 2:
            dynamic = (off, size)
        elif typ == 3:
            interpreter = data[off:off+size].rstrip(b'\0').decode()
    needed, soname, runpath = [], None, []
    if dynamic:
        tags = []
        for pos in range(dynamic[0], sum(dynamic), struct.calcsize(dyn_fmt)):
            tag, val = struct.unpack_from(dyn_fmt, data, pos)
            if not tag:
                break
            tags.append((tag, val))
        strtab = next((v for t, v in tags if t == 5), None)
        if strtab is not None:
            table = next((off+strtab-va for va, off, size in loads if va <= strtab < va+size), None)
            outside_load = table is None
            if table is None:
                # Preserve an anomaly in the report rather than dropping the
                # library from the dependency graph. Some stock files have an
                # appended dynamic string table described only by sections.
                shoff = struct.unpack_from(endian+('Q' if bits == 64 else 'I'), data, 40 if bits == 64 else 32)[0]
                shsize, shcount = struct.unpack_from(endian+'HH', data, 58 if bits == 64 else 46)
                for i in range(shcount):
                    sh = struct.unpack_from(endian+('IIQQQQIIQQ' if bits == 64 else 'IIIIIIIIII'), data, shoff+i*shsize)
                    if sh[3] <= strtab < sh[3]+sh[5]:
                        table = sh[4]+strtab-sh[3]
                        break
                if table is None:
                    raise ValueError('DT_STRTAB is outside both PT_LOAD and section address ranges')
            def string(n):
                start = table+n
                return data[start:data.index(b'\0', start)].decode()
            needed = [string(v) for t, v in tags if t == 1]
            soname = next((string(v) for t, v in tags if t == 14), None)
            runpath = [string(v) for t, v in tags if t in (15, 29)]
    return {'bits': bits, 'machine': struct.unpack_from(endian+'H', data, 18)[0],
            'interpreter': interpreter, 'needed': needed, 'soname': soname, 'runpath': runpath,
            'dynamic_strings_outside_load': locals().get('outside_load', False)}


def audit(dump, output):
    roots = {part: dump/f'{part}_a' for part in ('vendor', 'system', 'system_ext', 'product')}
    if (roots['system']/'system').is_dir():
        roots['system'] /= 'system'
    infos, providers = {}, collections.defaultdict(list)
    errors = []
    for part, root in roots.items():
        for directory in ('bin', 'lib', 'lib64'):
            folder = root/directory
            if not folder.is_dir():
                continue
            for p in sorted(folder.rglob('*')):
                if not p.is_file():
                    continue
                with p.open('rb') as f:
                    magic = f.read(4)
                if magic != b'\x7fELF':
                    continue
                path = '/'+part+'/'+p.relative_to(root).as_posix()
                try:
                    info = elf_info(p)
                except (ValueError, KeyError, StopIteration, struct.error) as exc:
                    errors.append({'path': path, 'error': str(exc)})
                    continue
                infos[path] = info
                if directory in ('lib', 'lib64'):
                    providers[(info['bits'], p.name)].append(path)
    services = []
    for p in sorted((roots['vendor']/'etc/init').rglob('*.rc')):
        for line in p.read_text(errors='replace').splitlines():
            match = re.match(r'\s*service\s+(\S+)\s+(\S+)', line)
            if match:
                exe = match[2].replace('/system/vendor/', '/vendor/')
                services.append({'name': match[1], 'executable': exe,
                    'source': '/vendor/'+p.relative_to(roots['vendor']).as_posix(),
                    'bits': infos.get(exe, {}).get('bits'),
                    'factory_only': 'factory' in p.name})
    external, unresolved = [], []
    for path, info in infos.items():
        if not path.startswith('/vendor/'):
            continue
        for need in info['needed']:
            found = providers.get((info['bits'], need), [])
            if not any(x.startswith('/vendor/') for x in found):
                row = {'consumer': path, 'bits': info['bits'], 'needed': need, 'stock_providers': found}
                (external if found else unresolved).append(row)
    report = {'elf_files': len(infos), 'parse_errors': errors,
        'vendor_executable_bits': dict(collections.Counter(str(info['bits']) for p, info in infos.items()
                                                           if p.startswith('/vendor/bin/'))),
        'vendor_init_services': services, 'vendor_dependencies_outside_vendor': external,
        'dependencies_without_loose_file_provider': unresolved,
        'note': 'APEX payloads, symlink aliases and Android namespace visibility require Linux validation.',
        'elf_inventory': infos}
    output.write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps({k: v for k, v in report.items() if k in ('elf_files', 'parse_errors', 'vendor_executable_bits')}, indent=2))
    print('Dependencies outside vendor:', len(external), '; not found as loose ELF files:', len(unresolved))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dump', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    audit(args.dump, args.output)
