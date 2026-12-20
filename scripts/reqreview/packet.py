"""Portable review packets. This module only needs Python's standard library."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from .spec import ROOT, SPEC, LocalFiles, Spec
from .terms import compose, need

# Read both spellings of module headers. Spec validates the composed module
# name against the same grammar as an on-disk import before using its body.
MODULE = re.compile(r"(?m)^# (?:模块|module) ([\w\u3099\u309a]+)\.req\n")


DEFAULT = SPEC / "current.list"


def roots(path=DEFAULT):
    items = [
        r.split("#", 1)[0].strip() for r in Path(path).read_text(encoding="utf-8-sig").splitlines()
    ]
    items = [compose(n) for n in items if n]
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
    if file.suffix == ".req":
        need(
            file.is_file() or (not file.stem.isascii() and file.parent.is_dir()),
            f"文件不存在 {value}",
        )
        return Spec(file.stem, file.parent.resolve())
    need(file.is_file(), f"文件不存在 {value}")
    need(file.suffix == ".txt", "请提供一个 .req 文件、带模块边界的 .txt 审查包，或内置示例名")
    parts = MODULE.split(file.read_text(encoding="utf-8-sig"))
    need(len(parts) >= 3, "审查包中未找到模块边界。原始自然语言草稿请用于 pack --source。")
    parts[1::2] = [compose(name) for name in parts[1::2]]
    sources = dict(zip(parts[1::2], parts[2::2], strict=True))
    need(len(sources) == (len(parts) - 1) // 2, "审查包里有重复模块")
    result = Spec(parts[-2], folder=file.resolve().parent, sources=sources)
    need(set(result.files) == set(sources), "审查包内存在未引用的多余模块")
    return result


def material_id(spec, source):
    # Fingerprint the exact material, never the author's verdict or solver output.
    data = json.dumps([source, spec.expand()], ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(data.encode("utf8")).hexdigest()


PACK_LABELS = {
    "zh": ("材料编号", "待核对的需求原文（JSON 字符串）", "本次待审规格"),
    "en": ("Material ID", "Original requirements (JSON string)", "Specification for review"),
    "ja": ("資料 ID", "要件の原文（JSON 文字列）", "レビュー対象の仕様"),
    "ko": ("자료 ID", "요구사항 원문(JSON 문자열)", "검토할 명세"),
}


def pack(spec, source=None, lang="zh"):
    need(lang in PACK_LABELS, "未知审查包语言")
    label, title, heading = PACK_LABELS[lang]
    reader = "reader.md" if lang == "zh" else f"reader.{lang}.md"
    guide = (ROOT / "assets" / reader).read_text(encoding="utf8").strip()
    body = ""
    if source is not None:
        need(bool(source.strip()), "提供的需求原文为空")
        # A JSON string leaves no raw module boundary inside supplied text.
        text = json.dumps(source, ensure_ascii=False)
        body = f"\n\n{label}　{material_id(spec, source)}\n\n## {title}\n\n{text}"
    return (
        guide + body + f"\n\n## {heading}\n\n" + spec.expand("模块" if lang == "zh" else "module")
    )
