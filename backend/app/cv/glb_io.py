"""
Reading and writing binary glTF.

A GLB is a small header followed by a JSON chunk describing the scene and a
BIN chunk holding vertex data. Rescaling a model only touches the JSON, so the
binary chunk is copied through byte for byte and a 115MB catalog stays 115MB.

Kept separate from any one script because both the catalog builder and any
future mesh tooling need it, and neither should have to import the other.
"""

from __future__ import annotations

import json
import struct
from pathlib import Path

_JSON_CHUNK = 0x4E4F534A
_BIN_CHUNK = 0x004E4942


def read_glb(path: Path) -> tuple[dict, bytes]:
    data = path.read_bytes()
    magic, _version, _length = struct.unpack_from("<4sII", data, 0)
    if magic != b"glTF":
        raise ValueError(f"{path.name}: not a GLB")

    gltf: dict | None = None
    binary = b""
    offset = 12
    while offset < len(data):
        chunk_len, chunk_type = struct.unpack_from("<II", data, offset)
        offset += 8
        chunk = data[offset:offset + chunk_len]
        if chunk_type == _JSON_CHUNK:
            gltf = json.loads(chunk)
        elif chunk_type == _BIN_CHUNK:
            binary = chunk
        offset += chunk_len
    if gltf is None:
        raise ValueError(f"{path.name}: no JSON chunk")
    return gltf, binary


def write_glb(path: Path, gltf: dict, binary: bytes) -> None:
    """Serialise a GLB. Both chunks must be 4-byte aligned per the spec —
    JSON padded with spaces, BIN with zeros."""
    json_bytes = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    json_bytes += b" " * ((4 - len(json_bytes) % 4) % 4)
    bin_bytes = binary + b"\x00" * ((4 - len(binary) % 4) % 4)

    total = 12 + 8 + len(json_bytes) + (8 + len(bin_bytes) if bin_bytes else 0)
    out = bytearray()
    out += struct.pack("<4sII", b"glTF", 2, total)
    out += struct.pack("<II", len(json_bytes), _JSON_CHUNK) + json_bytes
    if bin_bytes:
        out += struct.pack("<II", len(bin_bytes), _BIN_CHUNK) + bin_bytes
    path.write_bytes(bytes(out))


def repair_materials(gltf: dict) -> int:
    """Fix materials that render black because a metal level was never set.

    glTF defaults `metallicFactor` to 1, fully metal. A model exported with a
    colour texture and no metal setting therefore becomes a metal surface that
    reflects only the environment, and under the viewer's neutral lighting that
    is black, however good the texture is. A textured surface with no
    metallic-roughness map cannot sensibly be fully metal, so it is set to
    non-metal. Plain-colour metals (chrome, brass) have no colour texture and
    are left alone, and so is any material that carries a metal map.

    Returns how many materials were changed.
    """
    changed = 0
    for material in gltf.get("materials", []):
        pbr = material.setdefault("pbrMetallicRoughness", {})
        if "baseColorTexture" in pbr and "metallicRoughnessTexture" not in pbr \
                and pbr.get("metallicFactor", 1.0) >= 0.9:
            pbr["metallicFactor"] = 0.0
            changed += 1
    return changed


def apply_scene_transform(gltf: dict, scale: float, yaw_deg: float = 0.0) -> dict:
    """Scale the scene uniformly and optionally turn it about the vertical axis.

    One wrapper node carries both, applied once and leaving every existing node
    untouched. The turn is about Y (glTF's up), so the model stays on the floor
    and only swaps which way its long side runs.
    """
    import math

    nodes = gltf.setdefault("nodes", [])
    scenes = gltf.setdefault("scenes", [{"nodes": list(range(len(nodes)))}])
    scene_index = gltf.get("scene", 0)
    if scene_index >= len(scenes):
        scene_index = 0
        gltf["scene"] = 0
    roots = scenes[scene_index].get("nodes", [])
    if not roots:
        return gltf

    node = {"name": "catalog_transform", "scale": [scale, scale, scale], "children": list(roots)}
    if yaw_deg:
        half = math.radians(yaw_deg) / 2.0
        node["rotation"] = [0.0, math.sin(half), 0.0, math.cos(half)]   # x, y, z, w
    nodes.append(node)
    scenes[scene_index]["nodes"] = [len(nodes) - 1]
    return gltf


def apply_scene_scale(gltf: dict, scale: float) -> dict:
    """Wrap the scene's roots in one node carrying a uniform scale.

    Touching the roots' own transforms would compound with whatever they
    already carry; a fresh parent applies the correction exactly once and
    leaves every existing node untouched.
    """
    nodes = gltf.setdefault("nodes", [])
    scenes = gltf.setdefault("scenes", [{"nodes": list(range(len(nodes)))}])
    scene_index = gltf.get("scene", 0)
    if scene_index >= len(scenes):
        scene_index = 0
        gltf["scene"] = 0

    roots = scenes[scene_index].get("nodes", [])
    if not roots:
        return gltf

    nodes.append({
        "name": "catalog_scale",
        "scale": [scale, scale, scale],
        "children": list(roots),
    })
    scenes[scene_index]["nodes"] = [len(nodes) - 1]
    return gltf
