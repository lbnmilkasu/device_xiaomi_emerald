#!/usr/bin/env python3
"""Recover stock service metadata from local OS3 ELF/DEX; no network writes.

Optional analysis dependencies: pip install lief capstone
This tool is not required to build Android. Parameter names/behavior are not
recoverable from signatures alone; see the separate implementation notes.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import zipfile


class Dex:
    def __init__(self, data):
        self.data = data
        if not data.startswith(b'dex\n'):
            raise ValueError('Expected ordinary DEX input')
        size, offset = struct.unpack_from('<II', data, 0x38)
        self.strings = []
        for i in range(size):
            address = struct.unpack_from('<I', data, offset+4*i)[0]
            _, pos = self.uleb(address)
            self.strings.append(data[pos:data.index(b'\0', pos)].decode('utf-8', errors='replace'))
        size, offset = struct.unpack_from('<II', data, 0x40)
        self.types = [self.strings[struct.unpack_from('<I', data, offset+4*i)[0]] for i in range(size)]

    def uleb(self, pos):
        value, shift = 0, 0
        while shift < 35:
            byte = self.data[pos]; pos += 1
            value |= (byte & 127) << shift
            if byte < 128:
                return value, pos
            shift += 7
        raise ValueError('Invalid ULEB128')

    def value(self, pos):
        header = self.data[pos]; pos += 1
        typ, count = header & 31, (header >> 5)+1
        if typ == 30:
            return None, pos
        if typ == 31:
            return bool(header >> 5), pos
        raw = self.data[pos:pos+count]; pos += count
        if typ == 23:
            return self.strings[int.from_bytes(raw, 'little')], pos
        if typ in (0, 2, 3, 4, 6):
            return int.from_bytes(raw, 'little', signed=typ != 3), pos
        raise ValueError(f'Unsupported static DEX value {typ}')

    def constants(self, descriptor):
        size, offset = struct.unpack_from('<II', self.data, 0x60)
        fields_offset = struct.unpack_from('<I', self.data, 0x54)[0]
        for i in range(size):
            cls = struct.unpack_from('<8I', self.data, offset+32*i)
            if self.types[cls[0]] != descriptor:
                continue
            static_count, pos = self.uleb(cls[6])
            for _ in range(3):
                _, pos = self.uleb(pos)
            names, index = [], 0
            for _ in range(static_count):
                diff, pos = self.uleb(pos); index += diff
                _, pos = self.uleb(pos)
                name = struct.unpack_from('<I', self.data, fields_offset+8*index+4)[0]
                names.append(self.strings[name])
            if not cls[7]:
                return {}
            count, pos = self.uleb(cls[7])
            result = {}
            for j in range(count):
                result[names[j]], pos = self.value(pos)
            return result
        return None


def native_abi(path):
    import lief
    import capstone
    elf = lief.parse(str(path))
    disassembler = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
    rows, version = [], None
    for symbol in elf.exported_symbols:
        if not symbol.value or not symbol.size:
            continue
        if '11BnMtkSF_ext19getInterfaceVersionEPi' in symbol.name:
            instructions = disassembler.disasm(bytes(elf.get_content_from_virtual_address(symbol.value, symbol.size)), symbol.value)
            values = [int(m[1], 0) for ins in instructions if ins.mnemonic == 'mov'
                      and (m := re.fullmatch(r'w\d+, #(0x[0-9a-f]+|\d+)', ins.op_str))]
            values = [v for v in values if 0 < v < 100]
            if len(set(values)) != 1:
                raise ValueError('Ambiguous native version')
            version = values[0]
        marker = '11BpMtkSF_ext'
        if not symbol.name.startswith('_ZN') or marker not in symbol.name:
            continue
        tail = symbol.name.split(marker, 1)[1]
        match = re.match(r'(\d+)(.*)', tail)
        if not match:
            continue
        count = int(match[1]); name = match[2][:count]; signature = match[2][count:]
        instructions = list(disassembler.disasm(bytes(elf.get_content_from_virtual_address(symbol.value, symbol.size)), symbol.value))
        values = [int(m[1], 0) for ins in instructions if ins.mnemonic == 'mov'
                  and (m := re.fullmatch(r'w1, #(0x[0-9a-f]+|\d+)', ins.op_str))]
        if len(set(values)) != 1:
            raise ValueError('Ambiguous Binder transaction: '+name)
        primitive = re.fullmatch(r'E([il]*)Pb', signature)
        args = [{'i': 'int32', 'l': 'int64'}[c] for c in primitive[1]] if primitive else []
        result = 'bool' if primitive else {'getDisplayFrameCount': 'int64',
                   'getInterfaceVersion': 'int32', 'getInterfaceHash': 'string16'}[name]
        rows.append({'id': values[0], 'name': name, 'arguments': args, 'returns': result,
                     'symbol': symbol.name, 'address': symbol.value})
    hashes = set(re.findall(rb'(?<![0-9a-f])[0-9a-f]{40}(?![0-9a-f])', path.read_bytes()))
    if len(hashes) != 1 or version is None:
        raise ValueError('Ambiguous native metadata')
    return {'descriptor': 'vendor.mediatek.framework.mtksf_ext.IMtkSF_ext', 'version': version,
            'hash': hashes.pop().decode(), 'transactions': sorted(rows, key=lambda x: x['id']),
            'source_sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


def java_abi(path):
    interface, stub = None, None
    descriptor = 'Lvendor/mediatek/hardware/mbrainj/IMBrainJava'
    with zipfile.ZipFile(path) as archive:
        for name in archive.namelist():
            if name.endswith('.dex'):
                dex = Dex(archive.read(name))
                interface = dex.constants(descriptor+';') or interface
                stub = dex.constants(descriptor+'$Stub;') or stub
    if interface is None or stub is None:
        raise ValueError('IMBrainJava classes missing')
    return {'descriptor': descriptor[1:].replace('/', '.'), 'version': interface['VERSION'],
            'hash': interface['HASH'], 'transactions': {k.removeprefix('TRANSACTION_'): v
                for k, v in stub.items() if k.startswith('TRANSACTION_')},
            'source_sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dump', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = {'native': native_abi(args.dump/'vendor_a/lib64/vendor.mediatek.framework.mtksf_ext-V7-ndk.so'),
              'java': java_abi(args.dump/'system_ext_a/framework/mediatek-services.jar')}
    args.output.write_text(json.dumps(result, indent=2)+'\n')
    print('Recovered native V'+str(result['native']['version'])+' and Java V'+str(result['java']['version']))
