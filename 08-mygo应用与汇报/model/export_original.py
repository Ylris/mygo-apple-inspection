"""Export the original report's test predictions using its unchanged training script.

Run from any directory with the project Python. The archived script also produces
figures and cross-validation summaries, which stay in a temporary directory.
"""
import hashlib
import json
from pathlib import Path
import runpy
import sys
from tempfile import NamedTemporaryFile, TemporaryDirectory

import numpy as np
from sklearn.metrics import confusion_matrix, roc_auc_score
from sklearn.model_selection import train_test_split


STAGE = Path(__file__).resolve().parents[1]
SOURCE = STAGE.parent / "00-项目规划" / "首次汇报复现"
OUTPUT = STAGE / "web" / "original-models.json"
MODELS = ("LR", "LRQ", "SVM")


def archived_run():
    script = SOURCE / "analysis.py"
    args = sys.argv
    with TemporaryDirectory(prefix="mygo-original-") as scratch:
        try:
            sys.argv = [str(script), str(SOURCE / "apple_quality.csv"), scratch]
            return runpy.run_path(str(script))
        finally:
            sys.argv = args


def main():
    archived = json.loads((SOURCE / "results.json").read_text())
    run = archived_run()
    frame = run["df"]
    _, indices = train_test_split(np.arange(len(frame)), test_size=.2,
                                  stratify=run["y"], random_state=42)
    np.testing.assert_array_equal(run["Xte"], frame.iloc[indices][run["F"]].values)
    np.testing.assert_array_equal(run["yte"], run["y"][indices])
    ids = frame.iloc[indices]["A_id"].astype(int).tolist()
    if len(set(ids)) != archived["n"]["test"]:
        raise ValueError("The archive must contain one unique A_id per test record.")

    models = []
    for name in MODELS:
        scores = run["S"][name]
        threshold = run["DEF"][name]
        labels = run["yte"]
        predictions = (scores >= threshold).astype(int)
        np.testing.assert_array_equal(predictions, run["fitted"][name].predict(run["Xte"]))
        auc = float(roc_auc_score(labels, scores))
        np.testing.assert_allclose(auc, archived["auc"][name]["auc"], rtol=0, atol=1e-12)
        tn, fp, fn, tp = confusion_matrix(labels, predictions).ravel().tolist()
        matrix = dict(tn=tn, fp=fp, fn=fn, tp=tp)
        if any(archived["cm"][name][key] != count for key, count in matrix.items()):
            raise ValueError(f"{name}: confusion counts differ from the original report.")
        models.append(dict(key=name, name=run["NAME"][name], default=threshold,
                           auc=auc, counts=matrix))
    rows = []
    for i, sample_id in enumerate(ids):
        scores = [float(run["S"][key][i]) for key in MODELS]
        rows.append(dict(id=sample_id, label=int(run["yte"][i]),
                         features=run["Xte"][i].tolist(), scores=scores,
                         predictions=[int(score >= m["default"]) for score, m in zip(scores, models)]))
    # Thresholds are chosen using training-fold predictions, then checked on untouched test rows.
    oof = [dict(label=int(label), scores=[float(run["OOF"][key][i]) for key in MODELS])
           for i, label in enumerate(run["ytr"])]
    payload = dict(oof=oof, features=run["F"], models=models, rows=sorted(rows, key=lambda r: r["id"]),
                   source="Apple Quality", split="分层留出 20%，随机种子 42",
                   sha256={n:hashlib.sha256((SOURCE / n).read_bytes()).hexdigest()
                           for n in ("analysis.py", "apple_quality.csv", "results.json")})
    with NamedTemporaryFile("w", encoding="utf-8", dir=OUTPUT.parent, delete=False) as stream:
        json.dump(payload, stream, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        stream.write("\n")
        temp = Path(stream.name)
    temp.chmod(0o644)
    temp.replace(OUTPUT)
    print(f"{len(rows)} unique held-out records; verified all original AUC and confusion counts.")


if __name__ == "__main__":
    main()
