#!/usr/bin/env python3
"""Extract vendor_boot from a full OTA and verify its manifest/content hashes."""
import argparse
import bz2
import hashlib
import json
import lzma
from pathlib import Path
import re
import struct
import stat
import zipfile
from check_recovery_vendor_boot import vendor_boot, entries


def fields(data):
    pos = 0
    result = {}
    def varint():
        nonlocal pos
        value = shift = 0
        while True:
            b = data[pos]
            pos += 1
            value |= (b & 127) << shift
            if not b & 128:
                return value
            shift += 7
            assert shift < 70
    while pos < len(data):
        key = varint()
        num, wire = key >> 3, key & 7
        if wire == 0:
            value = varint()
        elif wire == 2:
            length = varint()
            value = data[pos:pos+length]
            assert len(value) == length
            pos += length
        elif wire in (1, 5):
            length = 8 if wire == 1 else 4
            value = data[pos:pos+length]
            pos += length
        else:
            raise ValueError('Unsupported protobuf wire type')
        result.setdefault(num, []).append(value)
    return result


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--aosp-root', type=Path, default=Path.cwd())
    ap.add_argument('--ota', type=Path, required=True)
    ap.add_argument('--output', type=Path, required=True)
    ap.add_argument('--report', type=Path, required=True)
    args = ap.parse_args()
    root = args.aosp_root.resolve()
    proto = (root/'system/update_engine/update_metadata.proto').read_text()
    def tag(pattern):
        return int(re.search(pattern, proto).group(1))
    partition_tag = tag(r'repeated\s+PartitionUpdate\s+partitions\s*=\s*(\d+)')
    name_tag = tag(r'(?:optional|required)\s+string\s+partition_name\s*=\s*(\d+)')
    info_tag = tag(r'(?:optional|required)\s+PartitionInfo\s+new_partition_info\s*=\s*(\d+)')
    ops_tag = tag(r'repeated\s+InstallOperation\s+operations\s*=\s*(\d+)')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.ota) as z, args.ota.open('rb') as archive:
        zi = z.getinfo('payload.bin')
        assert zi.compress_type == zipfile.ZIP_STORED
        archive.seek(zi.header_offset)
        local = archive.read(30)
        assert local[:4] == b'PK\x03\x04'
        name_len, extra_len = struct.unpack_from('<HH', local, 26)
        payload_start = zi.header_offset+30+name_len+extra_len
        archive.seek(payload_start)
        head = archive.read(24)
        assert head[:4] == b'CrAU'
        version, manifest_size, signature_size = struct.unpack('>QQI', head[4:])
        assert version == 2 and manifest_size < 100*1024*1024
        manifest = fields(archive.read(manifest_size))
        block = manifest.get(3, [4096])[0]
        matches = [fields(p) for p in manifest[partition_tag]
                   if fields(p).get(name_tag) == [b'vendor_boot']]
        assert len(matches) == 1
        partition = matches[0]
        info = fields(partition[info_tag][0])
        size, expected = info[1][0], info[2][0].hex()
        assert size == 67108864
        data_start = payload_start+24+manifest_size+signature_size
        kinds = {}
        with args.output.open('wb') as output:
            output.truncate(size)
            for encoded in partition[ops_tag]:
                op = fields(encoded)
                kind = op[1][0]
                kinds[str(kind)] = kinds.get(str(kind), 0)+1
                extents = [fields(e) for e in op[6]]
                length = sum(e[2][0]*block for e in extents)
                if kind in (6, 7):
                    decoded = bytes(length)
                else:
                    offset, count = op.get(2, [0])[0], op[3][0]
                    assert 0 <= data_start+offset and data_start+offset+count <= payload_start+zi.file_size
                    archive.seek(data_start+offset)
                    data = archive.read(count)
                    if 8 in op:
                        assert hashlib.sha256(data).digest() == op[8][0]
                    if kind == 0:
                        decoded = data
                    elif kind == 1:
                        decoded = bz2.decompress(data)
                    elif kind == 8:
                        decoded = lzma.decompress(data)
                    else:
                        raise ValueError('Not a supported full-OTA operation: '+str(kind))
                assert len(decoded) == length
                cursor = 0
                for e in extents:
                    start, count = e[1][0]*block, e[2][0]*block
                    assert start+count <= size
                    output.seek(start)
                    output.write(decoded[cursor:cursor+count])
                    cursor += count
        actual_hash = sha(args.output)
        assert actual_hash == expected, (actual_hash, expected)
    built = root/'out/target/product/emerald/vendor_boot.img'
    a, b = vendor_boot(args.output), vendor_boot(built)
    def files(image):
        return {(index, path): value
                for index, (_, _, data) in enumerate(image['fragments'])
                for path, value in entries(data, root/'out/host/linux-x86/bin/lz4',
                                           include_metadata=True).items()}
    af, bf = files(a), files(b)
    different = [p for p in sorted(af.keys() | bf.keys()) if af.get(p) != bf.get(p)]
    header_equal = all(a[k] == b[k] for k in ['addresses', 'cmdline', 'dtb', 'bootconfig', 'board_name', 'board_ids'])
    fragment_layout_equal = [(kind, name) for kind, name, _ in a['fragments']] == [(kind, name) for kind, name, _ in b['fragments']]
    hardlinks = [p for p, value in af.items() if stat.S_ISREG(value[0]) and value[2][2] > 1]
    assert not hardlinks, ('Regular hardlink groups need explicit verification', hardlinks)
    def unsigned(path):
        image = path.read_bytes()
        assert image[-64:-60] == b'AVBf'
        size = struct.unpack_from('>Q', image, len(image)-52)[0]
        assert 0 < size < len(image)-64
        return image[:size]
    unsigned_payload, unsigned_built = unsigned(args.output), unsigned(built)
    unsigned_equal = unsigned_payload == unsigned_built
    result = dict(payload_manifest_sha256=expected, extracted_sha256=actual_hash,
                  built_sha256=sha(built), operation_types=kinds,
                  header_equal=header_equal, different_ramdisk_files=different,
                  fragment_layout_equal=fragment_layout_equal,
                  verified_file_ownership_and_device_metadata=True,
                  identical_unsigned_image=unsigned_equal,
                  unsigned_image_bytes=len(unsigned_payload),
                  unsigned_image_sha256=hashlib.sha256(unsigned_payload).hexdigest(),
                  equivalent_boot_content=header_equal and not different and fragment_layout_equal,
                  errors=[] if header_equal and not different and fragment_layout_equal else ['ota-vendor-boot-content-differs'])
    args.report.write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result), flush=True)
    return bool(result['errors'])


if __name__ == '__main__':
    raise SystemExit(main())
