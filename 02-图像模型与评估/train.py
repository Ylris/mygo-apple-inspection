"""Train the frozen ResNet-18 + logistic baseline on data/manifest.csv."""
import hashlib
import json
from pathlib import Path
import tempfile
from urllib.request import urlopen
import shutil

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from PIL import Image
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix, roc_auc_score, roc_curve
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

from model import ARTIFACTS, Encoder, HEAD, ROOT, WEIGHTS, WEIGHTS_SHA256, WEIGHTS_URL

BATCH_SIZE = 32
MANIFEST = ROOT / "data" / "manifest.csv"


def ensure_weights():
    if WEIGHTS.is_file():
        return
    with tempfile.NamedTemporaryFile(dir=ARTIFACTS, delete=False) as output:
        pending = Path(output.name)
    try:
        with urlopen(WEIGHTS_URL, timeout=60) as response, pending.open("wb") as output:
            shutil.copyfileobj(response, output)
        with pending.open("rb") as downloaded:
            if hashlib.file_digest(downloaded, "sha256").hexdigest() != WEIGHTS_SHA256:
                raise ValueError("下载的预训练权重 SHA256 与官方文件不符。")
        pending.replace(WEIGHTS)
    finally:
        pending.unlink(missing_ok=True)


def extract_features(paths):
    encoder = Encoder()
    print(f"Extracting {len(paths)} images on {encoder.device}", flush=True)
    results = []
    for start in range(0, len(paths), BATCH_SIZE):
        batch = []
        for path in paths[start:start + BATCH_SIZE]:
            with Image.open(ROOT / path) as image:
                batch.append(image.copy())
        results.append(encoder.encode(batch))
        if start % (BATCH_SIZE * 20) == 0:
            print(f"Encoded {start + len(batch)}/{len(paths)}", flush=True)
    return np.concatenate(results).astype(np.float64)


def load_manifest():
    rows = pd.read_csv(MANIFEST)
    if rows.path.duplicated().any() or not set(rows.label.unique()) == {0, 1}:
        raise ValueError("清单必须每张图片一行，标签为 0 / 1。")
    if set(rows.split.unique()) != {"train", "val", "test"}:
        raise ValueError("清单必须提供 train/val/test 划分。")
    for split, labels in rows.groupby("split").label:
        if set(labels) != {0, 1}:
            raise ValueError(f"{split} 需要同时含正常图与缺陷图。")
    return rows


def validation_threshold(y, scores):
    # Fixed 0.001 score grid matches the demo. Break ties by fewer false positives.
    pos = np.sort(scores[y == 1])
    neg = np.sort(scores[y == 0])
    cutoffs = np.linspace(0, 1, 1001)
    tp = len(pos) - np.searchsorted(pos, cutoffs, side="left")
    fp = len(neg) - np.searchsorted(neg, cutoffs, side="left")
    numerator = tp * len(neg) - fp * len(pos)
    best = np.flatnonzero(numerator == numerator.max())
    best = best[fp[best] == fp[best].min()]
    return float(cutoffs[best[len(best) // 2]])


def metrics(y, scores, threshold):
    tn, fp, fn, tp = confusion_matrix(y, scores >= threshold, labels=[0, 1]).ravel()
    return {
        "n": len(y), "tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp),
        "tpr": float(tp / (tp + fn)), "fpr": float(fp / (fp + tn)),
        "accuracy": float((tp + tn) / len(y)), "auc": float(roc_auc_score(y, scores)),
    }


def write_json(path, document):
    pending = path.with_suffix(".tmp")
    pending.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    pending.replace(path)


def run():
    ARTIFACTS.mkdir(exist_ok=True)
    rows = load_manifest()
    ensure_weights()
    features = extract_features(rows.path.tolist())
    train, val, test = [rows.split.eq(name).to_numpy() for name in ("train", "val", "test")]
    y = rows.label.to_numpy()
    classifier = make_pipeline(StandardScaler(), LogisticRegression(C=0.1, max_iter=2000))
    classifier.fit(features[train], y[train])
    scores = classifier.predict_proba(features)[:, 1]
    threshold = validation_threshold(y[val], scores[val])
    scale, lr = classifier.steps[0][1], classifier.steps[1][1]
    head = {
        "encoder": "ResNet18_Weights.IMAGENET1K_V1",
        "preprocessing": "RGB, preserve aspect ratio and pad to 224x224, ImageNet normalization",
        "positive": "visible defect", "threshold": threshold, "coef": lr.coef_[0].tolist(),
        "intercept": float(lr.intercept_[0]), "mean": scale.mean_.tolist(), "scale": scale.scale_.tolist(),
    }
    svm = make_pipeline(StandardScaler(), SVC(C=1.0, kernel="rbf", gamma="scale"))
    svm.fit(features[train], y[train])
    # The SVM is a ranking comparison only. Its decision values are not probabilities.
    svm_test = svm.decision_function(features[test])
    report = {
        "unit": "image", "threshold": threshold,
        "threshold_rule": "maximum validation TPR-FPR on grid 0:0.001:1; prefer fewer validation FP, then middle grid point",
        "manifest_sha256": hashlib.sha256(MANIFEST.read_bytes()).hexdigest(),
        "count_train": int(train.sum()), "val": metrics(y[val], scores[val], threshold),
        "test": metrics(y[test], scores[test], threshold),
        "svm_rbf_auc_test": float(roc_auc_score(y[test], svm_test)),
        "test_by_subclass": {},
    }
    for split, mask in (("val", val), ("test", test)):
        preds = rows.loc[mask, ["path", "label", "subclass"]].copy()
        preds["score"] = scores[mask]
        preds.to_csv(ARTIFACTS / f"{split}_predictions.csv", index=False)
        if split == "test":
            for subclass, group in preds.groupby("subclass"):
                report["test_by_subclass"][subclass] = {
                    "n": int(len(group)),
                    "referred": int(group.score.ge(threshold).sum()),
                }
    fig, ax = plt.subplots(figsize=(6, 5), layout="constrained")
    for name, output, color in (("Logistic regression", scores[test], "#006d77"),
                                ("RBF SVM", svm_test, "#b45d19")):
        fpr, tpr, _ = roc_curve(y[test], output)
        ax.plot(fpr, tpr, label=f"{name} (AUC {roc_auc_score(y[test], output):.3f})", color=color)
    ax.scatter(report["test"]["fpr"], report["test"]["tpr"], color="#20262e",
               label=f"Fixed validation threshold {threshold:.3f}", zorder=4)
    ax.plot([0, 1], [0, 1], linestyle="--", linewidth=0.8, color="0.55")
    ax.set(xlabel="False positive rate", ylabel="True positive rate",
           title=f"Apple surface defects | Test images (n={test.sum()})", xlim=(-0.02, 1.02), ylim=(-0.02, 1.02))
    ax.legend(loc="lower right", fontsize=8)
    fig.savefig(ARTIFACTS / "roc.png", dpi=160)
    plt.close(fig)
    write_json(ARTIFACTS / "metrics.json", report)
    write_json(HEAD, head)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    run()
