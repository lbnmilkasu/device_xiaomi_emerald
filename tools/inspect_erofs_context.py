"""Read an inode's SELinux xattr from a raw/sparse EROFS image without mounting."""
from pathlib import Path
import bisect
import json
import struct
import sys


class Image:
    def __init__(self, path):
        self.stream = open(path, 'rb')
        header = self.stream.read(28)
        self.chunks = []
        if header[:4] == bytes.fromhex('3aff26ed'):
            _, major, _, file_header, chunk_header, block, total, count, _ = struct.unpack('<IHHHHIIII', header)
            if major != 1:
                raise ValueError('Unsupported sparse version')
            logical, physical = 0, file_header
            for _ in range(count):
                self.stream.seek(physical)
                kind, _, blocks, size = struct.unpack('<HHII', self.stream.read(12))
                length = blocks*block
                data = physical+chunk_header
                if kind == 0xCAC1:
                    assert size-chunk_header == length
                elif kind == 0xCAC2:
                    self.stream.seek(data)
                    data = self.stream.read(4)
                elif kind not in (0xCAC3, 0xCAC4):
                    raise ValueError('Unsupported sparse chunk')
                if length:
                    self.chunks.append((logical, logical+length, kind, data))
                    logical += length
                physical += size
            assert logical == total*block
        self.starts = [x[0] for x in self.chunks]

    def read(self, offset, length):
        if not self.chunks:
            self.stream.seek(offset)
            data = self.stream.read(length)
            if len(data) != length:
                raise ValueError('Truncated image')
            return data
        result = bytearray()
        while length:
            index = bisect.bisect_right(self.starts, offset)-1
            if index < 0:
                raise ValueError('Read outside sparse image')
            start, end, kind, source = self.chunks[index]
            n = min(length, end-offset)
            if n <= 0:
                raise ValueError('Read outside sparse image')
            if kind == 0xCAC1:
                self.stream.seek(source+offset-start)
                result.extend(self.stream.read(n))
            elif kind == 0xCAC2:
                shift = (offset-start)%4
                result.extend((source*((n+shift+3)//4))[shift:shift+n])
            elif kind == 0xCAC3:
                result.extend(bytes(n))
            else:
                raise ValueError('Invalid data chunk')
            offset += n
            length -= n
        return bytes(result)


class Erofs:
    def __init__(self, path):
        self.image = Image(path)
        sb = self.image.read(1024, 128)
        assert sb[:4] == bytes.fromhex('e2e1f5e0'), 'Not EROFS'
        self.block = 1 << sb[12]
        self.root = struct.unpack_from('<H', sb, 14)[0]
        self.meta, self.xattr = struct.unpack_from('<II', sb, 40)

    def inode(self, nid):
        offset = self.meta*self.block+nid*32
        data = self.image.read(offset, 64)
        flags, attrs, mode = struct.unpack_from('<HHH', data)
        size = struct.unpack_from('<Q' if flags & 1 else '<I', data, 8)[0]
        return {'offset': offset, 'inode_bytes': 64 if flags & 1 else 32,
                'layout': (flags >> 1) & 7, 'xattr_bytes': 12+(attrs-1)*4 if attrs else 0,
                'mode': mode, 'size': size, 'address': struct.unpack_from('<I', data, 16)[0]}

    def data(self, node):
        size, block = node['size'], self.block
        if node['layout'] == 0:
            return self.image.read(node['address']*block, size)
        if node['layout'] == 2:
            full, tail = divmod(size, block)
            return (self.image.read(node['address']*block, full*block) if full else b'') + self.image.read(
                node['offset']+node['inode_bytes']+node['xattr_bytes'], tail)
        raise ValueError('Compressed directory/symlink not supported')

    def children(self, node):
        data = self.data(node)
        for start in range(0, len(data), self.block):
            chunk = data[start:start+self.block]
            count = struct.unpack_from('<H', chunk, 8)[0]//12
            rows = [struct.unpack_from('<QHBB', chunk, i*12) for i in range(count)]
            for i, row in enumerate(rows):
                end = rows[i+1][1] if i+1 < count else len(chunk)
                name = chunk[row[1]:end].rstrip(b'\0').decode()
                if name not in ('.', '..'):
                    yield name, row[0]

    def lookup(self, path):
        nid = self.root
        for component in path.strip('/').split('/'):
            if not component:
                continue
            node = self.inode(nid)
            assert node['mode'] & 0xF000 == 0x4000
            found = next((child for name, child in self.children(node) if name == component), None)
            if found is None:
                raise FileNotFoundError(path)
            nid = found
        return nid

    def xattrs(self, node):
        if not node['xattr_bytes']:
            return {}
        raw = self.image.read(node['offset']+node['inode_bytes'], node['xattr_bytes'])
        shared_count = raw[4]
        candidates = []
        for i in range(shared_count):
            slot = struct.unpack_from('<I', raw, 12+i*4)[0]
            offset = self.xattr*self.block+slot*4
            header = self.image.read(offset, 4)
            nlen, index, vlen = struct.unpack('<BBH', header)
            candidates.append((index, self.image.read(offset+4, nlen), self.image.read(offset+4+nlen, vlen)))
        pos = 12+shared_count*4
        while pos+4 <= len(raw):
            nlen, index, vlen = struct.unpack_from('<BBH', raw, pos)
            candidates.append((index, raw[pos+4:pos+4+nlen], raw[pos+4+nlen:pos+4+nlen+vlen]))
            pos += (4+nlen+vlen+3) & ~3
        return {(index, name): value for index, name, value in candidates}

    def selinux_context(self, path):
        value = self.xattrs(self.inode(self.lookup(path))).get((6, b'selinux'))
        return value.rstrip(b'\0').decode() if value else None


if __name__ == '__main__':
    fs = Erofs(sys.argv[1])
    print(json.dumps({path: fs.selinux_context(path) for path in sys.argv[2:]}, indent=2))
