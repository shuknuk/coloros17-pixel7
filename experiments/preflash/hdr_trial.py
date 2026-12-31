"""Generate a standalone trial DEX. Never rewrite an APK or a staged tree."""
import argparse
import hashlib
from pathlib import Path
import struct
import zlib
import zipfile

ORIGINAL = "0f3d5551338bc0a5013963787dffe35c61ea006d520cb95323121d4574e81319"
OFFSET = 0x33F662  # PersonalActivity.onCreate + 0xe5 code units
CALL = bytes.fromhex("71 10 51 64 08 00")  # invoke-static {v8}, HdrWindowHelper.a(Window)


def transform(source, restore=False):
    data = bytearray(source)
    expected, replacement = CALL, bytes(6)  # three nop instructions
    if restore:
        expected, replacement = replacement, expected
    if data[OFFSET:OFFSET+6] != expected:
        raise ValueError("Unexpected HDR call site")
    if not restore and hashlib.sha256(source).hexdigest() != ORIGINAL:
        raise ValueError("Unsupported Wallpapers classes6.dex")
    data[OFFSET:OFFSET+6] = replacement
    data[12:32] = hashlib.sha1(data[32:]).digest()
    struct.pack_into("<I", data, 8, zlib.adler32(data[12:]))
    if restore and (hashlib.sha256(data).hexdigest() != ORIGINAL or transform(data) != source):
        raise ValueError("Unrecognized trial DEX")
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Wallpapers.apk or trial DEX for --restore")
    parser.add_argument("output", type=Path)
    parser.add_argument("--restore", action="store_true")
    args = parser.parse_args()
    if args.restore:
        result = transform(args.source.read_bytes(), True)
    else:
        with zipfile.ZipFile(args.source) as apk:
            original = apk.read("classes6.dex")
        result = transform(original)
        if transform(result, True) != original:
            raise ValueError("Round trip failed")
    with args.output.open("xb") as stream:
        stream.write(result)
    print(hashlib.sha256(result).hexdigest(), args.output)
