"""Lossless byte deltas for consecutive screenshots."""

import argparse
import hashlib
import struct
import zlib
from pathlib import Path

MAX_FRAME = 16 * 1024 * 1024
BLOCK_SIZE = 16_384
_HEADER = struct.Struct(">4s32s32sI")
_BLOCK = struct.Struct(">BH")
_MAGIC = b"BDL1"
_MAX_PACKET = _HEADER.size + MAX_FRAME + (MAX_FRAME // BLOCK_SIZE) * (64 + _BLOCK.size)


def _check_frame(data):
    if not 0 < len(data) <= MAX_FRAME:
        raise ValueError(f"frame size must be between 1 and {MAX_FRAME} bytes")


def _block_dictionary(base, offset):
    start = min(max(0, offset - 8192), max(0, len(base) - 32768))
    return base[start:start + 32768]


def _shifted_dictionary(raw, shift):
    # Identical JPEG scan data can resume on a different bit after a small edit.
    return (int.from_bytes(raw, "big") >> shift).to_bytes(len(raw), "big") if shift else raw


def pack(base: bytes, current: bytes) -> bytes:
    """Return a patch from base to current. A patch may exceed the original size."""
    _check_frame(base)
    _check_frame(current)
    payload = bytearray(_HEADER.pack(_MAGIC, hashlib.sha256(base).digest(),
                                    hashlib.sha256(current).digest(), len(current)))
    for at in range(0, len(current), BLOCK_SIZE):
        block = current[at:at + BLOCK_SIZE]
        raw = _block_dictionary(base, at)
        probes = [block[i:i + 16] for i in range(384, len(block) - 16, 2048)]
        best, alignment = raw, 0
        score = sum(probe in raw for probe in probes)
        if score * 2 <= len(probes) and probes:
            for shift in range(1, 8):
                candidate = _shifted_dictionary(raw, shift)
                hits = sum(probe in candidate for probe in probes)
                if hits > score:
                    best, alignment, score = candidate, shift, hits
                if score == len(probes):
                    break
        encoder = zlib.compressobj(1, wbits=-15, zdict=best)
        chunk = encoder.compress(block) + encoder.flush()
        payload.extend(_BLOCK.pack(alignment, len(chunk)))
        payload.extend(chunk)
    return bytes(payload)


def unpack(base: bytes, patch: bytes) -> bytes:
    """Rebuild the exact target bytes or raise ValueError for a bad base or patch."""
    _check_frame(base)
    if not _HEADER.size < len(patch) <= _MAX_PACKET:
        raise ValueError("invalid patch size")
    magic, expected_base, expected_target, size = _HEADER.unpack_from(patch)
    if magic != _MAGIC or not 0 < size <= MAX_FRAME:
        raise ValueError("invalid patch header")
    if hashlib.sha256(base).digest() != expected_base:
        raise ValueError("base digest mismatch")
    output = bytearray()
    pos = _HEADER.size
    for at in range(0, size, BLOCK_SIZE):
        if pos + _BLOCK.size > len(patch):
            raise ValueError("incomplete patch header")
        shift, length = _BLOCK.unpack_from(patch, pos)
        pos += _BLOCK.size
        if shift > 7 or not length or pos + length > len(patch):
            raise ValueError("incomplete patch")
        limit = min(size - at, BLOCK_SIZE)
        stream = zlib.decompressobj(-15, zdict=_shifted_dictionary(_block_dictionary(base, at), shift))
        try:
            chunk = stream.decompress(patch[pos:pos + length], limit + 1)
        except zlib.error as exc:
            raise ValueError("invalid patch compression") from exc
        if len(chunk) != limit or not stream.eof or stream.unused_data or stream.unconsumed_tail:
            raise ValueError("invalid patch block")
        output.extend(chunk)
        pos += length
    if pos != len(patch) or hashlib.sha256(output).digest() != expected_target:
        raise ValueError("patch digest mismatch")
    return bytes(output)


def _read(path, maximum):
    with path.open("rb") as handle:
        data = handle.read(maximum + 1)
    if len(data) > maximum:
        raise ValueError(f"{path.name} exceeds the {maximum} byte limit")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("pack", "unpack"))
    parser.add_argument("base", type=Path, help="original reference file")
    parser.add_argument("source", type=Path, help="new file to pack, or patch to unpack")
    parser.add_argument("output", type=Path, help="new path (existing files are never replaced)")
    args = parser.parse_args()
    try:
        base = _read(args.base, MAX_FRAME)
        if args.action == "pack":
            source = _read(args.source, MAX_FRAME)
            result = pack(base, source)
        else:
            source = _read(args.source, _MAX_PACKET)
            result = unpack(base, source)
        with args.output.open("xb") as handle:
            handle.write(result)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"{len(source):,} -> {len(result):,} bytes")
    if args.action == "pack" and len(result) >= len(source):
        print("No size saving. Keep the original file instead.")


if __name__ == "__main__":
    main()
