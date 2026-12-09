"""Sample clear frames of a single apple and summarize threshold decisions."""

from dataclasses import dataclass
import math

import cv2
import numpy as np
from PIL import Image


@dataclass
class AppleFrame:
    seconds: float
    image: Image.Image


def video_frames(path, start=0, end=0, count=8):
    """Pick one clear, visually distinct view from each temporal interval."""
    if not path:
        raise ValueError("请先选择单果滚动视频。")
    if not all(math.isfinite(v) and v >= 0 for v in (start, end)):
        raise ValueError("起止时间须为非负的有限秒数。")
    capture = cv2.VideoCapture(str(path))
    try:
        fps = capture.get(cv2.CAP_PROP_FPS)
        length = capture.get(cv2.CAP_PROP_FRAME_COUNT)
        if not capture.isOpened() or not (0 < fps < 1000 and 0 < length < 1e9):
            raise ValueError("读取视频失败，请使用可播放的本地 MP4 或 MOV。")
        first = math.ceil(start * fps)
        last = int(length) if end == 0 else min(int(length), math.ceil(end * fps))
        if last - first < count:
            raise ValueError("有效时段太短，请选择苹果完整经过的时段。")
        boundaries = np.linspace(first, last, count + 1, dtype=int)
        selected, thumbnails = [], []
        for left, right in zip(boundaries[:-1], boundaries[1:]):
            candidates = np.unique(np.linspace(left, right - 1, min(right-left, 5), dtype=int))
            # Prefer the middle view. Nearby frames can replace a blurry one.
            for index in sorted(candidates, key=lambda i: abs(i - (left + right - 1) / 2)):
                capture.set(cv2.CAP_PROP_POS_FRAMES, int(index))
                ok, frame = capture.read()
                if not ok or frame is None:
                    continue
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                target = min(1.0, 320 / max(gray.shape))
                gray = cv2.resize(gray, None, fx=target, fy=target, interpolation=cv2.INTER_AREA)
                if gray.std() < 8 or cv2.Laplacian(gray, cv2.CV_32F).var() < 12:
                    continue
                thumbnail = cv2.resize(gray, (32, 32), interpolation=cv2.INTER_AREA).astype('float32')
                if any(np.mean(np.abs(thumbnail - other)) < 1.5 for other in thumbnails):
                    continue
                thumbnails.append(thumbnail)
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                selected.append(AppleFrame(float(index) / fps, Image.fromarray(rgb)))
                break
        if len(selected) != count:
            raise ValueError(f"仅取得 {len(selected)}/{count} 个清晰且有变化的画面。请截取苹果正在滚动的时段，或在清晰光照下重拍。")
        return selected
    finally:
        capture.release()


def counts(records, threshold):
    tp = fp = tn = fn = 0
    for row in records:
        positive = row["label"] == 1
        flagged = row["score"] >= threshold
        if positive:
            tp += int(flagged)
            fn += int(not flagged)
        else:
            fp += int(flagged)
            tn += int(not flagged)
    return tp, fn, fp, tn


def judgement(score, threshold):
    return "复检" if score >= threshold else "放行"
