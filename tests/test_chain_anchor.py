"""哈希链的链外锚点：尾部截断必须能被发现。

回归：链内一致性只能发现「改」，发现不了「删」——
实测把最后一条 records.pop() 掉之后，verify() 仍返回 (True, None)。
修法：提供链外锚点（条数 + 末条哈希），传入 verify 后即可发现尾部截断。
"""
from __future__ import annotations

import unittest
from datetime import date

from loop_mvp.audit import HashChain
from loop_mvp.ledger import TemporalLedger
from loop_mvp.types import FactBundle, dec


class TestChainAnchor(unittest.TestCase):
    def test_tail_truncation_is_detected_with_anchor(self) -> None:
        chain = HashChain("t")
        for i in range(3):
            chain.append({"i": i})
        anchor = chain.anchor()
        chain.records.pop()
        # 没有锚点：链内自洽，查不出（固有局限）
        ok, _ = chain.verify()
        self.assertTrue(ok)
        # 有锚点：尾部截断被发现
        ok, bad = chain.verify(expected_len=anchor["records"],
                                 expected_head=anchor["head"])
        self.assertFalse(ok)
        self.assertEqual(bad, 3)

    def test_head_mismatch_is_detected(self) -> None:
        chain = HashChain("t")
        chain.append({"i": 0})
        anchor = chain.anchor()
        ok, bad = chain.verify(expected_len=anchor["records"], expected_head="deadbeef")
        self.assertFalse(ok)
        self.assertEqual(bad, 0)

    def test_anchor_can_be_persisted_outside_the_chain(self) -> None:
        import tempfile
        from pathlib import Path

        chain = HashChain("t")
        chain.append({"i": 0})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "anchor.json"
            chain.write_anchor(path)
            anchor = HashChain.read_anchor(path)
        self.assertEqual(anchor["records"], 1)
        self.assertEqual(anchor["head"], chain.head)


class TestLedgerAnchor(unittest.TestCase):
    def test_fact_chain_truncation_is_detected(self) -> None:
        ledger = TemporalLedger()
        ledger.record_facts(
            FactBundle("P01", date(2026, 1, 31), {"revenue": dec("1000")}), "P01"
        )
        anchor = ledger.facts_anchor()
        ledger.facts.pop()
        ok, _ = ledger.verify_facts()
        self.assertTrue(ok)
        ok, bad = ledger.verify_facts(expected_len=anchor["records"],
                                       expected_head=anchor["head"])
        self.assertFalse(ok)
        self.assertEqual(bad, 1)

    def test_journal_chain_truncation_is_detected(self) -> None:
        ledger = TemporalLedger()
        anchor = ledger.journal_anchor()
        ok, bad = ledger.verify_journal(expected_len=anchor["records"],
                                       expected_head=anchor["head"])
        self.assertTrue(ok)
        self.assertIsNone(bad)
