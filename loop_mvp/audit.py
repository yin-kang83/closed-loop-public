"""哈希链审计：任何判定/事实/凭证/经验入链，可校验、可定位篡改。

结构：每条记录 = payload + prev_hash + record_hash，
record_hash = sha256(canonical_json({seq, payload, prev_hash}))。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .types import canonical_json, sha256_hex


def _record_hash(seq: int, payload: Dict[str, Any], prev_hash: str) -> str:
    return sha256_hex(canonical_json({"seq": seq, "payload": payload, "prev_hash": prev_hash}))


@dataclass
class HashChain:
    """append-only 哈希链；``records`` 是唯一事实源。"""

    name: str = "audit"
    records: List[Dict[str, Any]] = field(default_factory=list)

    @property
    def head(self) -> str:
        return self.records[-1]["record_hash"] if self.records else "GENESIS"

    def append(self, payload: Dict[str, Any]) -> str:
        seq = len(self.records)
        prev = self.head
        rec = {
            "seq": seq,
            "payload": payload,
            "prev_hash": prev,
            "record_hash": _record_hash(seq, payload, prev),
        }
        self.records.append(rec)
        return rec["record_hash"]

    def anchor(self) -> Dict[str, Any]:
        """链外锚点：记录条数 + 末条哈希。

        链内一致性只能发现「改」，**发现不了「删」**：删掉最后一条后，
        剩下的链依然自洽（实测 3 条删 1 条，verify() 仍返回 True）。
        把本方法的返回值登记到链外（日志 / 邮件 / 另一系统），
        才能用 verify(expected_len=..., expected_head=...) 发现尾部截断。
        """
        return {"records": len(self.records), "head": self.head}

    def write_anchor(self, path: Path) -> None:
        """把锚点写到链外的文件（登记到链外，才防得住「删」）。"""
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(canonical_json(self.anchor()) + "\n", encoding="utf-8")

    @classmethod
    def read_anchor(cls, path: Path) -> Dict[str, Any]:
        """读回链外锚点。"""
        return json.loads(path.read_text(encoding="utf-8").strip())

    def verify(self, expected_len: Optional[int] = None,
               expected_head: Optional[str] = None) -> Tuple[bool, Optional[int]]:
        """返回 (是否完整, 第一个坏记录下标)。

        传入链外锚点（anchor()）时可发现**尾部截断**：
        条数对不上返回 (False, 期望条数)，末条哈希对不上返回 (False, 末条下标)。
        不传锚点则只能发现「改」不能发现「删」——这是固有局限，不是 bug。
        """
        if expected_len is not None and len(self.records) != expected_len:
            return False, expected_len
        prev = "GENESIS"
        for i, rec in enumerate(self.records):
            if rec.get("seq") != i or rec.get("prev_hash") != prev:
                return False, i
            expected = _record_hash(i, rec["payload"], prev)
            if rec.get("record_hash") != expected:
                return False, i
            prev = rec["record_hash"]
        if expected_head is not None and self.head != expected_head:
            return False, len(self.records) - 1
        return True, None

    def find(self, record_hash: str) -> Optional[Dict[str, Any]]:
        for rec in self.records:
            if rec["record_hash"] == record_hash:
                return rec
        return None

    def to_jsonl(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8", newline="\n") as fh:
            for rec in self.records:
                fh.write(canonical_json(rec) + "\n")

    @classmethod
    def from_jsonl(cls, path: Path, name: str = "audit") -> "HashChain":
        chain = cls(name=name)
        with path.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    chain.records.append(json.loads(line))
        return chain
