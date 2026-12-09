"""Fit the visible-rot head using the same fixed visual groups as the defect model."""
import hashlib
import sys
from pathlib import Path

from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
sys.path.insert(0, str(ROOT / "02-图像模型与评估"))
from train import MANIFEST, extract_features, load_manifest, metrics, validation_threshold, write_json


def main():
    rows = load_manifest()
    features = extract_features(rows.path.tolist())
    masks = {split: rows.split.eq(split).to_numpy() for split in ("train", "val", "test")}
    targets = rows.subclass.eq("rot_defect").to_numpy().astype(int)
    pipeline = make_pipeline(StandardScaler(), LogisticRegression(C=0.1, max_iter=2000))
    pipeline.fit(features[masks["train"]], targets[masks["train"]])
    scores = pipeline.predict_proba(features)[:, 1]
    val = masks["val"]
    threshold = validation_threshold(targets[val], scores[val])
    scale, lr = pipeline.steps[0][1], pipeline.steps[1][1]
    write_json(OUT / "rot_classifier.json", {
        "encoder": "ResNet18_Weights.IMAGENET1K_V1", "positive": "rot_defect", "threshold": threshold,
        "coef": lr.coef_[0].tolist(), "mean": scale.mean_.tolist(),
        "scale": scale.scale_.tolist(), "intercept": float(lr.intercept_[0]),
    })
    report = {"unit": "image", "positive": "rot_defect", "negative": ["fresh", "bruise_defect", "scab_defect"],
              "count_train": int(masks["train"].sum()), "threshold": threshold,
              "threshold_rule": "maximize validation TPR-FPR over 0:0.001:1, fewer FP then middle cutoff",
              "manifest_sha256": hashlib.sha256(MANIFEST.read_bytes()).hexdigest()}
    for split in ("val", "test"):
        mask = masks[split]
        report[split] = metrics(targets[mask], scores[mask], threshold)
        subset = rows.loc[mask, ["path", "subclass"]].copy()
        subset["label"] = targets[mask]
        subset["score"] = scores[mask]
        subset[["path", "label", "subclass", "score"]].to_csv(OUT / f"rot_{split}_predictions.csv", index=False)
        if split == "test":
            report["test_by_subclass"] = {
                name: {"n": len(group), "rot_positive": int((group.score >= threshold).sum())}
                for name, group in subset.groupby("subclass")}
    write_json(OUT / "rot_metrics.json", report)
    print(report, flush=True)


if __name__ == "__main__":
    main()
