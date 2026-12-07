"""Extract Android v4 boot evidence; never modifies the input images.

Dependency: pip install --target python lz4
"""
from pathlib import Path, PurePosixPath
import gzip
import hashlib
import json
import re
import stat
import struct
import sys

sys.path.insert(0, str(Path(__file__).parent / 'python'))
import lz4.block
import lz4.frame


def decompress(data):
    if data.startswith(b'\x1f\x8b'):
        return gzip.decompress(data)
    if data.startswith(b'\x04\x22\x4d\x18'):
        return lz4.frame.decompress(data)
    if data.startswith(b'\x02\x21\x4c\x18'):
        out, pos = bytearray(), 4
        while pos + 4 <= len(data):
            size = struct.unpack_from('<I', data, pos)[0]
            pos += 4
            if not size:
                break
            if size > len(data) - pos:
                raise ValueError('Truncated legacy LZ4 block')
            out.extend(lz4.block.decompress(data[pos:pos+size], uncompressed_size=8*1024*1024))
            pos += size
        return bytes(out)
    return data


def cpio_extract(data, dest):
    """Keep symlinks in JSON, never create Windows symlinks or follow them."""
    pos, entries = 0, []
    while pos + 110 <= len(data):
        if data[pos:pos+6] not in (b'070701', b'070702'):
            if not data[pos:].strip(b'\0'):
                break
            raise ValueError(f'Unexpected CPIO magic at {pos}')
        fields = [int(data[pos+6+i*8:pos+14+i*8], 16) for i in range(13)]
        mode, size, nsize = fields[1], fields[6], fields[11]
        name = data[pos+110:pos+110+nsize-1].decode()
        pos = (pos+110+nsize+3) & ~3
        body = data[pos:pos+size]
        pos = (pos+size+3) & ~3
        if name == 'TRAILER!!!':
            # Some OEM ramdisks concatenate several independently padded CPIOs.
            next_header = data.find(b'070701', pos)
            if next_header < 0:
                break
            pos = next_header
            continue
        rel = PurePosixPath(name)
        if rel.is_absolute() or '..' in rel.parts or '\\' in name or ':' in name:
            raise ValueError(f'Unsafe archive member: {name}')
        entry = {'path': name, 'mode': oct(mode), 'uid': fields[2], 'gid': fields[3], 'size': size}
        target = dest.joinpath(*rel.parts)
        if stat.S_ISREG(mode):
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(body)
            entry['sha256'] = hashlib.sha256(body).hexdigest()
        elif stat.S_ISLNK(mode):
            entry['symlink'] = body.decode()
        entries.append(entry)
    dest.mkdir(parents=True, exist_ok=True)
    (dest/'cpio-metadata.json').write_text(json.dumps(entries, indent=2))
    return entries


def inspect(images, output):
    output.mkdir(parents=True, exist_ok=True)
    b = (images/'boot.img').read_bytes()
    assert b[:8] == b'ANDROID!'
    ksize, rsize, osver, hsize = struct.unpack_from('<4I', b, 8)
    assert struct.unpack_from('<I', b, 40)[0] == 4
    kernel = b[4096:4096+ksize]
    raw = decompress(kernel)
    banners = list(dict.fromkeys(re.findall(rb'Linux version \d[^\x00\n]+', raw)))
    assert len(banners) == 1, banners
    (output/'kernel').write_bytes(kernel)
    (output/'Image').write_bytes(raw)
    cfg_start = raw.find(b'IKCFG_ST')
    if cfg_start >= 0:
        cfg_end = raw.find(b'IKCFG_ED', cfg_start)
        (output/'kernel.config').write_bytes(gzip.decompress(raw[cfg_start+8:cfg_end]))
    info = {'linux_banner': banners[0].decode(errors='replace'), 'kernel_size': ksize,
            'kernel_sha256': hashlib.sha256(kernel).hexdigest(), 'boot_ramdisk_size': rsize,
            'boot_header_version': 4, 'os_version_field': osver,
            'boot_cmdline': b[44:1580].split(b'\0')[0].decode()}
    if rsize:
        off = 4096 + ((ksize+4095)//4096)*4096
        cpio_extract(decompress(b[off:off+rsize]), output/'boot_ramdisk')
    b = (images/'vendor_boot.img').read_bytes()
    assert b[:8] == b'VNDRBOOT'
    ver, page, kaddr, raddr, rsize = struct.unpack_from('<5I', b, 8)
    tags, header, dsize, daddr = struct.unpack_from('<IIIQ', b, 2092)
    tsize, tcount, esize, bcsize = struct.unpack_from('<4I', b, 2112)
    align = lambda n: ((n+page-1)//page)*page
    roff = align(header)
    doff = roff+align(rsize)
    toff = doff+align(dsize)
    bcoff = toff+align(tsize)
    (output/'dtb.img').write_bytes(b[doff:doff+dsize])
    (output/'bootconfig').write_bytes(b[bcoff:bcoff+bcsize])
    info['vendor_boot'] = {'header_version': ver, 'page_size': page, 'kernel_addr': kaddr,
        'ramdisk_addr': raddr, 'tags_addr': tags, 'dtb_addr': daddr, 'dtb_size': dsize,
        'cmdline': b[28:2076].split(b'\0')[0].decode(), 'ramdisk_size': rsize,
        'bootconfig': b[bcoff:bcoff+bcsize].decode(errors='replace'), 'fragments': []}
    for i in range(tcount):
        entry = toff+i*esize
        size, off, typ = struct.unpack_from('<3I', b, entry)
        name = b[entry+12:entry+44].split(b'\0')[0].decode()
        dest = output/f'vendor_ramdisk{i:02d}'
        entries = cpio_extract(decompress(b[roff+off:roff+off+size]), dest)
        info['vendor_boot']['fragments'].append({'name': name, 'type': typ, 'size': size,
            'offset': off, 'directory': dest.name, 'entry_count': len(entries)})
    if not tcount:
        cpio_extract(decompress(b[roff:roff+rsize]), output/'vendor_ramdisk00')
    (output/'boot-info.json').write_text(json.dumps(info, indent=2))
    print(json.dumps(info, indent=2))
    return info


if __name__ == '__main__':
    inspect(Path(sys.argv[1]), Path(sys.argv[2]))
