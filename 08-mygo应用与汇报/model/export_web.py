"""Export the two fitted heads on the original frozen encoder into a portable ONNX."""
import csv
import json
import shutil
import sys
from pathlib import Path

import cv2
import numpy as np
import onnx
import torch
from sklearn.metrics import roc_curve

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
WEB = OUT.parent / "web"
sys.path.insert(0, str(ROOT / "02-图像模型与评估"))
from model import Encoder, HEAD


def main():
    inputs = [json.loads(path.read_text()) for path in (OUT / "rot_classifier.json", HEAD)]
    encoder = Encoder().network.cpu()
    output = torch.nn.Linear(512, len(inputs))
    with torch.no_grad():
        for index, head in enumerate(inputs):
            weights = np.array(head["coef"]) / head["scale"]
            bias = head["intercept"] - np.dot(weights, head["mean"])
            output.weight[index].copy_(torch.tensor(weights))
            output.bias[index] = bias
    model = torch.nn.Sequential(encoder, output, torch.nn.Sigmoid()).eval()
    destination = WEB / "apple.onnx"
    torch.onnx.export(model, (torch.zeros(1, 3, 224, 224),), str(destination),
                      dynamo=False, opset_version=17, input_names=["photo"], output_names=["scores"])
    onnx.checker.check_model(str(destination))
    with (OUT / "rot_test_predictions.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    for kind, name in [("fresh", "fresh"), ("rot_defect", "rot"), ("bruise_defect", "bruise")]:
        row = next(row for row in rows if row["subclass"] == kind)
        shutil.copyfile(ROOT / row["path"], WEB / "examples" / f"{name}.jpg")
    sequence_root = ROOT / "04-整果验证/公开资料"
    golden = sequence_root / "frames/f360-apple-golden-3-r0/r0_223.jpg"
    shutil.copyfile(golden, WEB / "examples/golden.jpg")
    video = sequence_root / "videos/f360-apple-10-r0.mp4"
    shutil.copyfile(video, WEB / "examples/rolling.mp4")
    capture = cv2.VideoCapture(str(video))
    try:
        ok, first = capture.read()
        if not ok or not cv2.imwrite(str(WEB / "examples/rolling.jpg"), first):
            raise ValueError("Unable to create rolling-video thumbnail")
    finally:
        capture.release()
    fpr, tpr, _ = roc_curve([int(row["label"]) for row in rows], [float(row["score"]) for row in rows])
    report = json.loads((OUT / "rot_metrics.json").read_text())["test"]
    report["curve"] = list(zip(fpr, tpr))
    report["predictions"] = [[int(row["label"]), float(row["score"])] for row in rows]
    (WEB / "roc.json").write_text(json.dumps(report) + "\n")
    fruit_rule = json.loads((ROOT / "04-整果验证/results/test_metrics.json").read_text())
    config = {"rot":inputs[0]["threshold"], "photoDefect": inputs[1]["threshold"],
              "videoDefect":fruit_rule["threshold"]}
    (WEB / "rules.json").write_text(json.dumps(config, indent=2) + "\n")


if __name__ == "__main__":
    main()
