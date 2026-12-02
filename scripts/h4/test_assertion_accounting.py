#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Keep the physical assertion accounting tied to the committed record.

The physical run reported 167 PASS, while the enumerated H4-A through H4-G
checkpoint assertions total 136.  The reconciliation is only useful if the
equation, the per-checkpoint counts and the lifecycle itemization stay in
sync with the committed record.
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
ACCOUNTING = REPO / "manifests" / "h4-r3" / "assertion-accounting.json"
PHYSICAL = REPO / "manifests" / "h4-r3" / "physical-run.json"


class AssertionAccountingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.accounting = json.loads(ACCOUNTING.read_text(encoding="utf-8"))
        cls.physical = json.loads(PHYSICAL.read_text(encoding="utf-8"))

    def test_checkpoint_subtotal(self):
        cp = self.accounting["checkpoint_assertions"]
        self.assertEqual(cp["total_pass"], sum(cp[k] for k in "ABCDEFG"))
        self.assertEqual(cp["total_pass"], 136)

    def test_lifecycle_items_and_categories(self):
        life = self.accounting["lifecycle_assertions"]
        items = life["items"]
        self.assertEqual(len(items), life["total_pass"])
        self.assertEqual(len(items), 31)
        counts: dict[str, int] = {}
        for item in items:
            counts[item["category"]] = counts.get(item["category"], 0) + 1
        self.assertEqual(counts, life["categories"])

    def test_reported_equation(self):
        totals = self.accounting["reported_totals"]
        self.assertEqual(
            self.accounting["checkpoint_assertions"]["total_pass"]
            + self.accounting["lifecycle_assertions"]["total_pass"],
            totals["pass"])
        self.assertEqual(totals["pass"] + totals["fail"]
                         + totals["classified"], totals["records"])

    def test_matches_the_committed_physical_record(self):
        checkpoints = self.physical["execution"]["checkpoints"]
        expected = {"A": 21, "B": 11, "C": 11, "D": 9,
                    "E": 31, "F": 19, "G": 34}
        for name, count in expected.items():
            self.assertEqual(checkpoints[name]["pass"], count)
            self.assertEqual(checkpoints[name]["fail"], 0)
        result = self.physical["execution"]["result"]
        self.assertEqual(result["pass"], 167)
        self.assertEqual(result["fail"], 3)
        self.assertEqual(result["classified"], 4)

    def test_fail_and_classified_records(self):
        reconciliation = self.accounting["reconciliation"]
        self.assertEqual(set(reconciliation["fail_records"]), {
            "teardown guest experimental state",
            "teardown module removal",
            "teardown",
        })
        classified = reconciliation["classified_records"]
        self.assertEqual(classified["OBSERVED"], 3)
        self.assertEqual(classified["NOT_QUALIFIED"], 1)
        self.assertEqual(classified["checkpoint"], "G")

    def test_allocated_size_is_not_the_shmem_delta(self):
        staging = self.accounting["staging_measurement"]
        self.assertEqual(staging["allocated_staging_kb"], 5240)
        self.assertEqual(staging["shmem_delta_observed_kb"], 5444)
        self.assertNotEqual(staging["allocated_staging_kb"],
                            staging["shmem_delta_observed_kb"])


def main() -> int:
    suite = unittest.defaultTestLoader.loadTestsFromModule(
        sys.modules[__name__])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if result.wasSuccessful():
        print("H4_ASSERTION_ACCOUNTING PASS")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
