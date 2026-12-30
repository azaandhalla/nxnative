"""Builds small synthetic Unity asset bundles for tests (no game data).

A bundle is a UnityFS (version 7, 2020.3.18f1, LZ4HC) holding one SerializedFile
with Texture2D, Sprite and SpriteAtlas objects in the Switch layout: ASTC 4x4
block-linear textures whose pixels live in a separate .resS stream, sprites packed
into an atlas (the sprite carries only a render-data key).  Type trees come from
UnityPy's own bundled class database, not from any game file.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path
from dataclasses import dataclass, field

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import unitypy_safe   # noqa: E402  (before any UnityPy import)
from UnityPy.enums import BuildTarget, TextureFormat
from UnityPy.export.Texture2DConverter import image_to_texture2d
from UnityPy.helpers import TextureSwizzler, Tpk
from UnityPy.helpers.TypeTreeHelper import write_typetree
from UnityPy.helpers.UnityVersion import UnityVersion
from UnityPy.streams import EndianBinaryWriter

UnityPy = unitypy_safe.UnityPy

VERSION = '2020.3.18f1'
CLASS_TEXTURE2D = 28
CLASS_SPRITE = 213
CLASS_SPRITE_ATLAS = 687078895
SWITCH_BLOB_GOBS_LOG2 = 3   # 8 GOBs per block, as Switch builds of Unity write it


@dataclass
class TextureSpec:
    path_id: int
    name: str
    image: Image.Image            # RGBA, top row first
    swizzled: bool = True         # Switch block-linear ASTC 4x4; False = linear ASTC 4x4
    mips: int = 1


@dataclass
class SpriteSpec:
    path_id: int
    name: str
    size: tuple[int, int]         # sprite rect w, h
    atlas_rect: tuple[float, float, float, float]   # x, y, w, h in the atlas, origin bottom-left
    offset: tuple[float, float] = (0.0, 0.0)        # textureRectOffset inside the sprite
    pivot: tuple[float, float] = (0.5, 0.5)


@dataclass
class BundleSpec:
    textures: list[TextureSpec]
    sprites: list[SpriteSpec] = field(default_factory=list)
    atlas_texture: int = 0        # path_id of the texture the sprites are packed into
    atlas_path_id: int = 9000


def _zero(node):
    t = node.m_Type
    kids = node.m_Children
    if t in ('SInt8', 'SInt16', 'SInt32', 'SInt64', 'UInt8', 'UInt16', 'UInt32', 'UInt64',
             'int', 'unsigned int', 'long long', 'unsigned long long', 'short', 'unsigned short',
             'char', 'FileSize', 'Type*'):
        return 0
    if t in ('float', 'double'):
        return 0.0
    if t == 'bool':
        return False
    if t == 'string':
        return ''
    if t == 'TypelessData':
        return b''
    if t == 'pair':
        return (_zero(kids[0]), _zero(kids[1]))
    if kids and kids[0].m_Type == 'Array':
        return []
    return {c.m_Name: _zero(c) for c in kids}


def _fill(node, values):
    d = _zero(node)
    d.update(values)
    return d


def _pptr(path_id):
    return {'m_FileID': 0, 'm_PathID': path_id}


def _rect(x, y, w, h):
    return {'x': x, 'y': y, 'width': w, 'height': h}


def _guid(n):
    return {'data[0]': n, 'data[1]': n ^ 0x5A5A5A5A, 'data[2]': 7, 'data[3]': 11}


def level_gobs(rows: int) -> int:
    """GOBs per block height Unity uses for a mip level with this many ASTC block rows."""
    g = 1
    while g < 1 << SWITCH_BLOB_GOBS_LOG2 and g * 8 < rows:
        g *= 2
    return g


def switch_blob(gobs: int) -> list[int]:
    return [0, 0, 0, 0, 32, 0, 0, 0, gobs.bit_length() - 1, 0, 0, 0, 7, 0, 1, 0] + [0] * 80


def mip_images(spec: TextureSpec) -> list[Image.Image]:
    """The mip chain of the texture, each level boxed down from the one above."""
    out = [spec.image]
    for lv in range(1, spec.mips):
        out.append(spec.image.resize((max(1, spec.image.width >> lv), max(1, spec.image.height >> lv)),
                                     Image.Resampling.BOX))
    return out


def encode_texture(spec: TextureSpec) -> tuple[bytes, TextureFormat, list[int]]:
    """Pixel bytes of all mip levels as stored in the .resS, the format, and the platform blob.

    Switch levels are padded to whole GOBs and block-linear swizzled even when a level has a
    single GOB (UnityPy's own encoder treats that case as linear, so the swizzle is done here).
    """
    fmt = TextureFormat.ASTC_RGBA_4x4
    # Unity records the block height of level 0 in the blob: fewer GOBs for a short texture
    blob = switch_blob(level_gobs(-(-spec.image.height // 4))) if spec.swizzled else []
    out = bytearray()
    for img in mip_images(spec):
        unity = img.transpose(Image.Transpose.FLIP_TOP_BOTTOM)      # row 0 = bottom, as stored
        if spec.swizzled:
            g = level_gobs(-(-img.height // 4))
            pw, ph = TextureSwizzler.get_padded_texture_size(img.width, img.height, 4, 4, g)
            canvas = Image.new('RGBA', (pw, ph))
            canvas.paste(unity, (0, 0))
            linear, _ = image_to_texture2d(canvas, fmt, 0, None, flip=False)
            out += TextureSwizzler.swizzle(linear, pw, ph, 4, 4, g)
        else:
            linear, _ = image_to_texture2d(unity, fmt, 0, None, flip=False)
            out += linear
    return bytes(out), fmt, blob


def decode_mips(bundle: bytes, path_id: int) -> list[Image.Image]:
    """Every mip level of a Texture2D in a fixture bundle (RGBA, top row first)."""
    from UnityPy.export.Texture2DConverter import parse_image_data
    env = UnityPy.load(bundle)
    obj = next(o for o in env.objects if o.path_id == path_id)
    d = obj.parse_as_dict()
    res = next(f for n, f in env.file.files.items() if n.endswith('.resS'))
    swizzled = bool(d['m_PlatformBlob'])
    pos, out = d['m_StreamData']['offset'], []
    for lv in range(d['m_MipCount']):
        w, h = max(1, d['m_Width'] >> lv), max(1, d['m_Height'] >> lv)
        cols, rows = -(-w // 4), -(-h // 4)
        if swizzled:
            g = level_gobs(rows)
            pw, ph = TextureSwizzler.get_padded_texture_size(w, h, 4, 4, g)
            size = pw // 4 * (ph // 4) * 16
            linear = TextureSwizzler.deswizzle(bytes(res.bytes)[pos:pos + size], pw, ph, 4, 4, g)
            stride = pw // 4 * 16
            tight = b''.join(bytes(linear[r * stride:r * stride + cols * 16]) for r in range(rows))
        else:
            size = cols * rows * 16
            tight = bytes(res.bytes)[pos:pos + size]
        out.append(parse_image_data(tight, w, h, d['m_TextureFormat'], obj.version, 0, None).convert('RGBA'))
        pos += size
    return out


def build_serialized(spec: BundleSpec, cab: str) -> tuple[bytes, bytes]:
    """Returns (SerializedFile bytes, .resS bytes)."""
    uv = UnityVersion.from_str(VERSION)
    nodes = {c: Tpk.get_typetree_node(c, uv) for c in (CLASS_TEXTURE2D, CLASS_SPRITE, CLASS_SPRITE_ATLAS)}
    for root in nodes.values():
        for n in root.traverse():
            n.m_TypeFlags = 1 if n.m_Type == 'Array' else 0
            n.m_RefTypeHash = 0
    objects: list[tuple[int, int, bytes]] = []   # path_id, class_id, data

    def ser(class_id, value):
        w = EndianBinaryWriter(endian='<')
        write_typetree(value, nodes[class_id], w)
        return bytes(w.bytes)

    ress = bytearray()
    for t in spec.textures:
        data, fmt, blob = encode_texture(t)
        off = len(ress)
        ress += data
        ress += b'\0' * (-len(ress) % 16)
        d = _fill(nodes[CLASS_TEXTURE2D], {
            'm_Name': t.name, 'm_Width': t.image.width, 'm_Height': t.image.height,
            'm_CompleteImageSize': len(data), 'm_TextureFormat': int(fmt), 'm_MipCount': t.mips,
            'm_ColorSpace': 1, 'm_TextureDimension': 2, 'm_ImageCount': 1,
            'm_IsPreProcessed': bool(blob), 'm_PlatformBlob': list(blob),
            'm_TextureSettings': {'m_FilterMode': 1, 'm_Aniso': 1, 'm_MipBias': 0.0,
                                  'm_WrapU': 1, 'm_WrapV': 1, 'm_WrapW': 1},
            'm_StreamData': {'offset': off, 'size': len(data), 'path': f'archive:/{cab}/{cab}.resS'},
        })
        objects.append((t.path_id, CLASS_TEXTURE2D, ser(CLASS_TEXTURE2D, d)))

    render_map = []
    for i, s in enumerate(spec.sprites):
        key = (_guid(1000 + i), 21300000)
        x, y, w, h = s.atlas_rect
        render_map.append((key, {
            'texture': _pptr(spec.atlas_texture), 'alphaTexture': _pptr(0),
            'textureRect': _rect(x, y, w, h),
            'textureRectOffset': {'x': s.offset[0], 'y': s.offset[1]},
            'atlasRectOffset': {'x': -1.0, 'y': -1.0}, 'settingsRaw': 67,
            'uvTransform': {'x': 100.0, 'y': 0.0, 'z': 100.0, 'w': 0.0}, 'downscaleMultiplier': 1.0,
            'secondaryTextures': [],
        }))
        d = _fill(nodes[CLASS_SPRITE], {
            'm_Name': s.name, 'm_Rect': _rect(0.0, 0.0, float(s.size[0]), float(s.size[1])),
            'm_Offset': {'x': 0.0, 'y': 0.0}, 'm_Pivot': {'x': s.pivot[0], 'y': s.pivot[1]},
            'm_PixelsToUnits': 100.0, 'm_Extrude': 1, 'm_AtlasTags': ['Fixture'],
            'm_SpriteAtlas': _pptr(spec.atlas_path_id), 'm_RenderDataKey': key,
        })
        d['m_RD'].update({'texture': _pptr(0), 'textureRect': _rect(s.offset[0], s.offset[1], w, h),
                          'textureRectOffset': {'x': s.offset[0], 'y': s.offset[1]}})
        objects.append((s.path_id, CLASS_SPRITE, ser(CLASS_SPRITE, d)))
    if spec.sprites:
        d = _fill(nodes[CLASS_SPRITE_ATLAS], {
            'm_Name': 'Fixture', 'm_Tag': 'Fixture',
            'm_PackedSprites': [_pptr(s.path_id) for s in spec.sprites],
            'm_PackedSpriteNamesToIndex': [s.name for s in spec.sprites],
            'm_RenderDataMap': render_map,
        })
        objects.append((spec.atlas_path_id, CLASS_SPRITE_ATLAS, ser(CLASS_SPRITE_ATLAS, d)))

    # ---- SerializedFile v21, little endian, type trees enabled
    class_ids = sorted({c for _, c, _ in objects})
    meta = EndianBinaryWriter(endian='<')
    meta.write_string_to_null(VERSION)
    meta.write_int(int(BuildTarget.Switch))
    meta.write_boolean(True)
    meta.write_int(len(class_ids))
    for c in class_ids:
        meta.write_int(c)
        meta.write_boolean(False)
        meta.write_short(-1)
        meta.write_bytes(bytes([c & 0xFF] * 16))        # old type hash
        nodes[c].dump_blob(meta, 21)
        meta.write_int_array((), True)                    # type dependencies
    meta.write_int(len(objects))
    data = EndianBinaryWriter(endian='<')
    for path_id, c, blob in sorted(objects):
        meta.align_stream()
        meta.write_long(path_id)
        meta.write_u_int(data.Position)
        meta.write_u_int(len(blob))
        meta.write_int(class_ids.index(c))
        data.write_bytes(blob)
        data.align_stream(8)
    meta.write_int(0)       # script types
    meta.write_int(0)       # externals
    meta.write_int(0)       # ref types
    meta.write_string_to_null('')

    header_size = 20
    meta_size = meta.Length
    data_offset = header_size + meta_size
    data_offset += -data_offset % 16
    file_size = data_offset + data.Length
    out = bytearray(struct.pack('>IIII', meta_size, file_size, 21, data_offset))
    out += b'\0\0\0\0'      # little endian + reserved
    out += meta.bytes
    out += b'\0' * (data_offset - len(out))
    out += data.bytes
    return bytes(out), bytes(ress)


def build_bundle(spec: BundleSpec, cab: str = 'CAB-fixture0000000000000000000000') -> bytes:
    """A UnityFS bundle (LZ4HC, the layout Unity writes for Addressables)."""
    ser, ress = build_serialized(spec, cab)
    files = [(cab, 4, ser), (cab + '.resS', 0, ress)]
    body = b''.join(f[2] for f in files)
    info = EndianBinaryWriter(endian='>')
    info.write_bytes(b'\0' * 16)
    info.write_int(1)
    info.write_u_int(len(body))
    info.write_u_int(len(body))
    info.write_u_short(0)
    info.write_int(len(files))
    off = 0
    for name, flags, content in files:
        info.write_long(off)
        info.write_long(len(content))
        info.write_u_int(flags)
        info.write_string_to_null(name)
        off += len(content)
    raw_info = bytes(info.bytes)
    head = EndianBinaryWriter(endian='>')
    head.write_string_to_null('UnityFS')
    head.write_u_int(7)
    head.write_string_to_null('5.x.x')
    head.write_string_to_null(VERSION)
    head.write_long(0)
    head.write_u_int(len(raw_info))
    head.write_u_int(len(raw_info))
    head.write_u_int(0x40)
    head.align_stream(16)
    plain = bytes(head.bytes) + raw_info + body
    env = UnityPy.load(plain)
    # re-pack compressed with the flags Unity uses for Addressables bundles
    return bytes(env.file.save(packer=(67, 3)))


def unityfs_flags(bundle: bytes) -> int:
    """The archive flags word of a UnityFS header (holds the compression mode)."""
    pos = bundle.index(b'\0') + 1 + 4
    pos = bundle.index(b'\0', pos) + 1
    pos = bundle.index(b'\0', pos) + 1
    return struct.unpack_from('>I', bundle, pos + 16)[0]


def decode_texture(obj) -> Image.Image:
    """Decode a Texture2D object read from a bundle (top row first)."""
    return obj.read().image.convert('RGBA')


__all__ = ['TextureSpec', 'SpriteSpec', 'BundleSpec', 'build_bundle', 'unityfs_flags', 'decode_mips']
