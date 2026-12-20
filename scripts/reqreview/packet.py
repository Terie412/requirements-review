"""Portable review packets. This module only needs Python's standard library."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from .spec import ROOT, SPEC, LocalFiles, Spec
from .terms import need

MODULE = re.compile(r"(?m)^# 模块 ([a-z][a-z0-9_]*)\.req\n")


DEFAULT = SPEC / "current.list"


def roots(path=DEFAULT):
    items = [
        r.split("#", 1)[0].strip() for r in Path(path).read_text(encoding="utf-8-sig").splitlines()
    ]
    items = [n for n in items if n]
    need(items and len(items) == len(set(items)), "目录为空或条目重复")
    return items


def catalogue(index):
    """Use only explicitly listed roots. Each root resolves its own local, transitive imports."""
    path = Path(index).resolve()
    need(path.is_file(), f"缺少入口清单 {index}")
    folder = LocalFiles(path.parent)
    return {k: Spec(k, folder) for k in roots(path)}


def topics(file):
    if Path(file).suffix == ".list":
        return catalogue(file)
    s = load(file)
    return {s.name: s}


def example_name(value):
    return bool(re.fullmatch(r"[a-z][a-z0-9_]*", str(value)))


def load(value):
    file = Path(value)
    if example_name(value):
        return Spec(str(value))
    need(file.is_file(), f"文件不存在 {value}")
    if file.suffix == ".req":
        return Spec(file.stem, file.resolve().parent)
    need(file.suffix == ".txt", "请提供一个 .req 文件、带模块边界的 .txt 审查包，或内置示例名")
    parts = MODULE.split(file.read_text(encoding="utf-8-sig"))
    need(len(parts) >= 3, "审查包中未找到模块边界。原始自然语言草稿请用于 pack --source。")
    sources = dict(zip(parts[1::2], parts[2::2], strict=True))
    need(len(sources) == (len(parts) - 1) // 2, "审查包里有重复模块")
    result = Spec(parts[-2], folder=file.resolve().parent, sources=sources)
    need(set(result.files) == set(sources), "审查包内存在未引用的多余模块")
    return result


def material_id(spec, source):
    # Fingerprint the exact material, never the author's verdict or solver output.
    data = json.dumps([source, spec.expand()], ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(data.encode("utf8")).hexdigest()


def pack(spec, source=None):
    guide = (ROOT / "assets" / "reader.md").read_text(encoding="utf8").strip()
    body = ""
    if source is not None:
        need(bool(source.strip()), "提供的需求原文为空")
        # A JSON string leaves no raw module boundary inside supplied text.
        text = json.dumps(source, ensure_ascii=False)
        body = (
            "\n\n材料编号　"
            + material_id(spec, source)
            + "\n\n## 待核对的需求原文（JSON 字符串）\n\n"
            + text
        )
    return guide + body + "\n\n## 本次待审规格\n\n" + spec.expand()
