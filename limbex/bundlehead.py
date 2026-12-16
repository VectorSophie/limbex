"""Open a bundle for indexing without decompressing it whole: only the blocks that hold its serialized files
(object tables, names, containers) are decompressed; texture/audio/video data (.resS/.resource) never is.
The 327 MB bundle that took 4.7 GB to index takes ~0.3 GB. Header parsing follows UnityPy 1.25's
BundleFile.read_fs; anything it doesn't cover raises Unsupported and the caller falls back to UnityPy.load."""
import mmap
import os

import UnityPy
from UnityPy.enums import ArchiveFlags, ArchiveFlagsOld
from UnityPy.files.BundleFile import BlockInfo, BundleFile, DirectoryInfoFS
from UnityPy.streams import EndianBinaryReader

RESOURCE = (".ress", ".resource")


class Unsupported(Exception):
    pass


class _Blocks:
    """Just what File.read_files uses of a reader (Position, read, BaseOffset), decompressing blocks on demand."""

    def __init__(self, reader, start, blocks, decompress, base):
        self.reader, self.blocks, self.decompress, self.BaseOffset = reader, blocks, decompress, base
        self.Position, self.at = 0, []
        u = c = 0
        for b in blocks:
            self.at.append((u, start + c))
            u += b.uncompressedSize
            c += b.compressedSize
        self.size = u

    def read(self, n):
        lo, hi, out = self.Position, self.Position + n, bytearray()
        if hi > self.size:
            raise Unsupported(f"node runs past the data ({hi} > {self.size})")
        for i, (b, (u, c)) in enumerate(zip(self.blocks, self.at)):
            if u < hi and lo < u + b.uncompressedSize:
                self.reader.Position = c
                d = self.decompress(self.reader.read_bytes(b.compressedSize), b.uncompressedSize, b.flags, i)
                if len(d) != b.uncompressedSize:
                    raise Unsupported(f"block {i} decompressed to {len(d)} bytes, header says {b.uncompressedSize}")
                out += d[max(lo - u, 0):min(hi - u, b.uncompressedSize)]
        self.Position = hi
        return bytes(out)


class HeaderBundle(BundleFile):
    def read_fs(self, reader):
        if self.signature != "UnityFS":
            raise Unsupported(f"signature {self.signature}")
        reader.read_long()
        compressed, uncompressed, flags = reader.read_u_int(), reader.read_u_int(), reader.read_u_int()
        version = self.parse_version()
        old = (version < (2020,) or (version[0] == 2020 and version < (2020, 3, 34))
               or (version[0] == 2021 and version < (2021, 3, 2)) or (version[0] == 2022 and version < (2022, 1, 1)))
        self.dataflags = (ArchiveFlagsOld if old else ArchiveFlags)(flags)
        if self.dataflags & self.dataflags.UsesAssetBundleEncryption:
            raise Unsupported("encrypted bundle")
        if self.version >= 7 or (version[0] == 2019 and version >= (2019, 4, 15)):
            reader.align_stream(16)
            self._uses_block_alignment = True
        start = reader.Position
        if self.dataflags & ArchiveFlags.BlocksInfoAtTheEnd:
            reader.Position = reader.Length - compressed
            info = reader.read_bytes(compressed)
            reader.Position = start
        else:
            info = reader.read_bytes(compressed)
        info = EndianBinaryReader(self.decompress_data(info, uncompressed, self.dataflags), offset=start)
        info.read_bytes(16)
        blocks = [BlockInfo(info.read_u_int(), info.read_u_int(), info.read_u_short()) for _ in range(info.read_int())]
        nodes = [DirectoryInfoFS(info.read_long(), info.read_long(), info.read_u_int(), info.read_string_to_null())
                 for _ in range(info.read_int())]
        if blocks:
            self._block_info_flags = blocks[0].flags
        if isinstance(self.dataflags, ArchiveFlags) and self.dataflags & ArchiveFlags.BlockInfoNeedPaddingAtStart:
            reader.align_stream(16)
        data = _Blocks(reader, reader.Position, blocks, self.decompress_data, info.real_offset())
        if reader.Position + sum(b.compressedSize for b in blocks) > reader.Length:
            raise Unsupported("truncated bundle")
        return [n for n in nodes if not n.path.lower().endswith(RESOURCE)], data


def load(path):
    """-> UnityPy Environment with the bundle's serialized files (no resource data). Raises Unsupported."""
    try:
        with open(path, "rb") as fh:
            if fh.read(8) != b"UnityFS\0":  # plain .assets files, other bundle formats: the full loader handles them
                raise Unsupported("not a UnityFS bundle")
            mm = mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ)
    except OSError as e:  # the full loader reports it
        raise Unsupported(f"{type(e).__name__}: {e}") from e
    env = UnityPy.Environment()
    # as UnityPy.load sets it: references into other bundles are looked up only in this bundle's own folder
    # (otherwise the current directory is walked for every one: 10 s for a 122 MB bundle run from /tmp)
    env.path = os.path.dirname(os.path.abspath(path))
    try:  # a memoryview reads as bytes (an mmap passed directly is treated as a stream, which it isn't quite)
        name = os.path.basename(path)
        env.files[name] = env.file = HeaderBundle(EndianBinaryReader(memoryview(mm)), env, name=name)
    except Unsupported:
        raise
    except Exception as e:  # malformed: a header field pointing outside the file, a bad block, ...
        raise Unsupported(f"{type(e).__name__}: {e}") from e
    return env


class _Sizes(HeaderBundle):
    def read_fs(self, reader):
        nodes, data = super().read_fs(reader)
        self.sizes = (sum(n.size for n in nodes), data.size)
        return [], data  # read nothing


def sizes(path):
    """-> (bytes of serialized files, bytes of all uncompressed data) from the header alone. Raises Unsupported."""
    try:
        with open(path, "rb") as fh:
            if fh.read(8) != b"UnityFS\0":
                raise Unsupported("not a UnityFS bundle")
            mm = mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ)
        return _Sizes(EndianBinaryReader(memoryview(mm)), UnityPy.Environment(), name=os.path.basename(path)).sizes
    except Unsupported:
        raise
    except Exception as e:
        raise Unsupported(f"{type(e).__name__}: {e}") from e
