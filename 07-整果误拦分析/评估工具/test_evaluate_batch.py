"""Regression and rejection checks. Generated inputs and renamed media are test fixtures."""
import csv
import json
from pathlib import Path
import tempfile
import unittest

import cv2
import numpy as np

import evaluate_batch as app


def scored(uid, label, best, second):
    return dict(fruit_id=uid, label=label, frame_scores=json.dumps([best, second] + [0.1] * 6),
                frame_seconds=json.dumps(list(range(8))))


class PairedTests(unittest.TestCase):
    def test_boundaries_and_replacement(self):
        rows = [scored("normal", 0, 0.962, 0.8), scored("defect", 1, 0.99, 0.929)]
        paired, report = app.compare(rows)
        self.assertEqual([(r["baseline_review"], r["candidate_review"]) for r in paired], [(1, 0), (1, 1)])
        self.assertTrue(report["observed_criterion_met"])
        self.assertEqual((report["delta_fp"], report["delta_fn"]), (-1, 0))
        self.assertEqual(report["changed_objects"], ["normal"])
        rows[1] = scored("defect", 1, 0.99, 0.928)
        self.assertFalse(app.compare(rows)[1]["observed_criterion_met"])

    def test_historical_predictions_replay(self):
        expected = json.loads((app.STAGE / "回放指标.json").read_text())
        rows = app.read_csv(app.PREVIOUS / "results/test_per_fruit.csv")
        for row in rows:
            row["label"] = int(row["label"])
        paired, metrics = app.compare(rows)
        self.assertEqual(len(paired), 12)
        self.assertEqual(metrics["baseline"], expected["最高分"])
        self.assertEqual(metrics["candidate"], expected["第二高分"])

    def test_f360_source_rotation_alias(self):
        aliases = ["F360-Apple-10-r2", "https://github.com/fruits-360/repo/tree/hash/Training/Apple%2010",
                   "https://raw.githubusercontent.com/fruits-360/repo/hash/Test/apple_10/r1_2.jpg"]
        self.assertEqual({app.fruit360_class(value) for value in aliases}, {"apple-10"})

    def test_renamed_object_ids_and_exact_media(self):
        originals = app.read_csv(app.PREVIOUS / "整果评估清单.csv")
        chosen = [next(r for r in originals if r["label"]==key) for key in ("0", "1")]
        with tempfile.TemporaryDirectory() as directory:
            manifest = Path(directory) / "input.csv"
            rows = []
            for index, old in enumerate(chosen):
                rows.append(dict(old, fruit_id=f"renamed-{index}", split="test",
                                 media=str(app.PREVIOUS / old["media"]), source=f"source-{index}",
                                 batch_id="example", object_key=f"alias-{index}"))
            with manifest.open("w", newline="") as out:
                writer = csv.DictWriter(out, fieldnames=rows[0])
                writer.writeheader()
                writer.writerows(rows)
            with self.assertRaisesRegex(ValueError, "媒体哈希重复"):
                app.validate_batch(manifest)

    def test_reencoded_video_detected(self):
        first = app.read_csv(app.PREVIOUS / "整果评估清单.csv")[0]
        source = app.PREVIOUS / first["media"]
        signature = app.video_signature(source)
        with tempfile.TemporaryDirectory() as directory:
            dst = Path(directory) / "renamed.avi"
            cap = cv2.VideoCapture(str(source))
            width, height = (int(cap.get(k)) for k in (cv2.CAP_PROP_FRAME_WIDTH, cv2.CAP_PROP_FRAME_HEIGHT))
            writer = cv2.VideoWriter(str(dst), cv2.VideoWriter_fourcc(*"MJPG"),
                                     cap.get(cv2.CAP_PROP_FPS), (width, height))
            try:
                self.assertTrue(writer.isOpened())
                while True:
                    ok, frame = cap.read()
                    if not ok:
                        break
                    writer.write(frame)
            finally:
                writer.release()
                cap.release()
            self.assertNotEqual(app.digest(dst), app.digest(source))
            self.assertTrue(app.looks_reencoded(app.video_signature(dst), signature))
            unrelated = np.random.default_rng(7).integers(0, 256, signature.shape, dtype=np.int16)
            self.assertFalse(app.looks_reencoded(unrelated, signature))


if __name__ == "__main__":
    unittest.main()
