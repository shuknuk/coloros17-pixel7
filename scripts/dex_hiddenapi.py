"""Read numeric boot-DEX hidden-API flags, keyed by exact member signature.

Format: https://source.android.com/docs/core/runtime/dex-format#hiddenapi-class-data-item
An omitted flag and explicit whitelist both encode numeric zero. Never ignore
changes to nonzero restrictions when comparing a rebuilt framework DEX.
"""
import functools
import struct


def hiddenapi_flags(data, *, class_members=False):
    if data[:8] not in (b'dex\n039\0', b'dex\n040\0'):
        raise ValueError('Unsupported DEX format for hidden-API audit')

    def u32(offset):
        return struct.unpack_from('<I', data, offset)[0]

    def uleb(offset):
        value = 0
        for index in range(5):
            byte = data[offset]
            offset += 1
            value |= (byte & 127) << (7 * index)
            if byte < 128:
                return value, offset
        raise ValueError('Invalid ULEB128')

    strings, types, protos, fields, methods = [u32(o) for o in (0x3c, 0x44, 0x4c, 0x54, 0x5c)]

    @functools.cache
    def string(index):
        _, offset = uleb(u32(strings + 4 * index))
        return bytes(data[offset:data.index(b'\0', offset)])

    @functools.cache
    def typename(index):
        return string(u32(types + 4 * index))

    @functools.cache
    def prototype(index):
        _, result, parameters = struct.unpack_from('<III', data, protos + 12 * index)
        args = b'' if not parameters else b''.join(
            typename(struct.unpack_from('<H', data, parameters + 4 + 2 * i)[0])
            for i in range(u32(parameters)))
        return b'(' + args + b')' + typename(result)

    def signature(index, method):
        owner, kind, name = struct.unpack_from('<HHI', data, (methods if method else fields) + 8 * index)
        return (typename(owner), b'M' if method else b'F', string(name),
                prototype(kind) if method else typename(kind))

    map_offset = u32(0x34)
    hidden = None
    for i in range(u32(map_offset)):
        kind, _, count, offset = struct.unpack_from('<HHII', data, map_offset + 4 + 12 * i)
        if kind == 0xf000:
            if hidden is not None or count != 1:
                raise ValueError('Unexpected hidden-API section')
            hidden = offset
    result = {}
    classes = []
    for index in range(u32(0x60)):
        definition = u32(0x64) + index * 32
        members = []
        classes.append(members)
        cursor = u32(definition + 24)
        if not cursor:
            continue
        sizes = []
        for _ in range(4):
            size, cursor = uleb(cursor)
            sizes.append(size)
        flag_offset = u32(hidden + 4 + 4 * index) if hidden is not None else 0
        flag_cursor = hidden + flag_offset if flag_offset else None
        for group, count in enumerate(sizes):
            member = 0
            for _ in range(count):
                difference, cursor = uleb(cursor)
                member += difference
                _, cursor = uleb(cursor)  # Java access flags.
                if group >= 2:
                    _, cursor = uleb(cursor)  # Code-item offset.
                flag = 0
                if flag_cursor is not None:
                    flag, flag_cursor = uleb(flag_cursor)
                key = signature(member, group >= 2)
                if key in result:
                    raise ValueError('Duplicate encoded member')
                result[key] = flag
                members.append(key)
    return classes if class_members else result


def restore_hiddenapi_flags(data, original_flags):
    """Replace the hidden-API tail and relocate its map, preserving code and member IDs."""
    import hashlib
    import zlib

    classes = hiddenapi_flags(data, class_members=True)
    members = {member for group in classes for member in group}
    if members != original_flags.keys():
        raise ValueError('Rebuilt DEX member set changed')

    def encode(value):
        output = bytearray()
        while value >= 128:
            output.append((value & 127) | 128)
            value >>= 7
        output.append(value)
        return output

    section = bytearray(4 + 4 * len(classes))
    for index, group in enumerate(classes):
        flags = [original_flags[key] for key in group]
        if any(flags):
            struct.pack_into('<I', section, 4 + index * 4, len(section))
            for flag in flags:
                section.extend(encode(flag))
    struct.pack_into('<I', section, 0, len(section))
    map_offset = struct.unpack_from('<I', data, 0x34)[0]
    count = struct.unpack_from('<I', data, map_offset)[0]
    entries = [struct.unpack_from('<HHII', data, map_offset + 4 + 12*i) for i in range(count)]
    hidden = [entry for entry in entries if entry[0] == 0xf000]
    if len(hidden) != 1 or hidden[0][2] != 1:
        raise ValueError('Expected one existing hidden-API map entry')
    offset = hidden[0][3]
    ordered = sorted(entries, key=lambda item: item[3])
    if ordered[-2][0] != 0xf000 or ordered[-1][0] != 0x1000:
        raise ValueError('Expected hidden-API section immediately before final map')
    if map_offset + 4 + 12*count != len(data):
        raise ValueError('Unexpected trailing DEX data')
    output = bytearray(data[:offset])
    output.extend(section)
    output.extend(bytes((-len(output)) % 4))
    new_map = len(output)
    output.extend(struct.pack('<I', count))
    for kind, unused, size, position in entries:
        output.extend(struct.pack('<HHII', kind, unused, size,
                                  new_map if kind == 0x1000 else position))
    struct.pack_into('<I', output, 0x34, new_map)
    struct.pack_into('<I', output, 0x20, len(output))
    data_offset = struct.unpack_from('<I', output, 0x6c)[0]
    struct.pack_into('<I', output, 0x68, len(output) - data_offset)
    output[12:32] = hashlib.sha1(output[32:]).digest()
    struct.pack_into('<I', output, 8, zlib.adler32(output[12:]) & 0xffffffff)
    if hiddenapi_flags(output) != original_flags:
        raise ValueError('Hidden-API restoration failed')
    return bytes(output)
