"""鲁棒性实验的回归目标是可重复、无削顶、统计口径正确，保留失败样本。"""

import csv
import unittest
from collections import Counter

import numpy as np

from pipeline_robustness import CONDITIONS, FRAMES, ROOT, SIGN_BIT, measure, stimulus, summarize


def read_report(filename):
    with (ROOT / filename).open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


class RobustnessTests(unittest.TestCase):
    def test_design(self):
        self.assertGreaterEqual(FRAMES, 10)
        self.assertEqual(len({c.name for c in CONDITIONS}), len(CONDITIONS))
        self.assertEqual({c.snr for c in CONDITIONS if c.snr is not None}, {0, 10, 20, 40})
        self.assertEqual({c.amp for c in CONDITIONS if c.name.startswith("tone_")},
                         {0.8, 0.1, 0.01, 0.001, 0.0001})
        for frequency in (660, 880):
            pairs = [c for c in CONDITIONS if c.second_hz == frequency]
            self.assertTrue(any(c.amp == c.second_amp for c in pairs))
            self.assertTrue(any(c.amp < c.second_amp for c in pairs))
            self.assertTrue(any(c.amp > c.second_amp for c in pairs))

    def test_phase_and_snr(self):
        for c in CONDITIONS:
            phases = set()
            for i in range(FRAMES):
                pcm, meta = stimulus(c, i)
                self.assertEqual(meta["clipped_samples"], 0)
                self.assertLess(meta["input_peak_fs"], 1)
                self.assertTrue(np.all(abs(pcm) < SIGN_BIT - 1))
                if c.amp:
                    phases.add(meta["phase440_rad"])
                if c.snr is not None:
                    clean = c.amp * np.sin(np.arange(1024) * (2*np.pi*440/48000)
                                           + meta["phase440_rad"])
                    residual = pcm / 2**23 - clean
                    snr = 10 * np.log10(clean.dot(clean) / residual.dot(residual))
                    self.assertAlmostEqual(snr, meta["actual_snr_db"], places=8)
                    self.assertAlmostEqual(snr, c.snr, delta=0.001)
                else:
                    self.assertIsNone(meta["actual_snr_db"])
            if c.amp:
                self.assertEqual(len(phases), FRAMES)

    def test_replay_all_frames(self):
        saved = read_report("pipeline_robustness_results.csv")
        reports = read_report("pipeline_robustness_summary.csv")
        self.assertEqual(len(saved), FRAMES * len(CONDITIONS))
        for c, report in zip(CONDITIONS, reports, strict=True):
            group = [measure(c, i) for i in range(FRAMES)]
            records = [r for r in saved if r["case"] == c.name]
            self.assertEqual(len(records), FRAMES)
            for actual, record in zip(group, records, strict=True):
                self.check_record(actual, record)
            self.check_record(summarize(group), report)

    def check_record(self, actual, record):
        self.assertEqual(set(actual), set(record))
        for field, value in actual.items():
            if isinstance(value, float):
                self.assertAlmostEqual(value, float(record[field]), delta=1e-7, msg=field)
            else:
                self.assertEqual("" if value is None else str(value), record[field], field)

    def test_denominators_and_rejections(self):
        rows = read_report("pipeline_robustness_results.csv")
        for report in read_report("pipeline_robustness_summary.csv"):
            group = [r for r in rows if r["case"] == report["case"]]
            count = Counter(r["status"] for r in group)
            self.assertEqual(float(report["valid_rate"]), count["ok"] / FRAMES)
            if report["target"]:
                targets = report["target"].split("/")
                hits = sum(r["note"] in targets for r in group)
                self.assertEqual(float(report["target_rate"]), hits / FRAMES)
            else:
                self.assertEqual(report["target_rate"], "")
                self.assertEqual(report["mae_nearest_hz"], "")
            if report["case"] in ("dc", "silence"):
                self.assertEqual(count, {"zero_power": FRAMES})
            for r in group:
                if r["valid"] == "False":
                    self.assertEqual((r["note"], r["cents"]), ("", ""))


if __name__ == "__main__":
    unittest.main()
