"""Regression checks for video quality, inclusive thresholds, and data units."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import cv2
import numpy as np

from screening import counts, video_frames


class ScreeningTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

    def write_video(self, name, frames):
        path = Path(self.temp.name) / name
        writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 12, (160, 120))
        self.assertTrue(writer.isOpened(), "MJPG encoder unavailable")
        try:
            for frame in frames:
                writer.write(frame)
        finally:
            writer.release()
        return path

    def test_inclusive_threshold(self):
        rows = [dict(label=1, score=0.8), dict(label=1, score=0.4), dict(label=0, score=0.5)]
        self.assertEqual(counts(rows, 0.5), (1, 1, 1, 0))
        self.assertEqual(counts(rows, 0.4), (2, 0, 1, 0))

    def test_time_window_and_frame_selection(self):
        rng = np.random.default_rng(94)
        texture = rng.integers(0, 256, size=(40, 60, 3), dtype=np.uint8)
        background = np.full((120, 160, 3), 210, np.uint8)
        frames = []
        for index in range(48):
            image = background.copy()
            image[40:80, index * 2:index * 2 + 60] = texture
            frames.append(image)
        path = self.write_video("moving.avi", frames)
        sampled = video_frames(path, start=0.5, end=3.5)
        self.assertEqual(len(sampled), 8)
        times = [view.seconds for view in sampled]
        self.assertEqual(times, sorted(set(times)))
        self.assertGreaterEqual(times[0], 0.5)
        self.assertLess(times[-1], 3.5)

    def test_rejects_empty_blurred_and_static_clips(self):
        rng = np.random.default_rng(19)
        static = rng.integers(0, 256, size=(120, 160, 3), dtype=np.uint8)
        blank = np.full_like(static, 122)
        blurred = cv2.GaussianBlur(static, (31, 31), 12)
        for index, frame in enumerate((blank, blurred, static)):
            path = self.write_video(f"invalid{index}.avi", [frame] * 24)
            with self.subTest(index=index), self.assertRaisesRegex(ValueError, "清晰且有变化"):
                video_frames(path)


if __name__ == "__main__":
    unittest.main()
