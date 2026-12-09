"""Build quality risk models from grouped visual-head OOF scores and browser auxiliary estimates."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import sys
import subprocess

import numpy as np
import pandas as pd
from scipy.special import expit
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import PolynomialFeatures, StandardScaler
from sklearn.svm import SVC

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WEB = HERE.parent / "web"
sys.path.insert(0, str(ROOT / "02-图像模型与评估"))
from train import MANIFEST, extract_features, load_manifest, validation_threshold

RAW_KEYS = ["rot", "defect", "tableRisk", "tableRiskMissing"]
TRAIN_FILE = HERE / "quality-training-inputs.csv.gz"
BROWSER_FILE = HERE / "quality-browser-inputs.json.gz"
KEYS = ["linear", "quadratic", "svm"]
NAMES = ["线性逻辑回归", "二次逻辑回归", "RBF SVM"]
SEED = 20261209


def records(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as f:
        data = pd.DataFrame(json.load(f)).set_index("path")
    if not data.index.is_unique:
        raise ValueError("Duplicate image paths in browser results")
    return data


def prepare(sensory_path):
    rows = load_manifest()
    sens = records(sensory_path)
    if set(sens.index) != set(rows.path):
        raise ValueError("Browser auxiliary scores must cover exactly the full manifest")
    rows = rows.loc[rows.split == "train"].copy().reset_index(drop=True)
    rows["tableRisk"] = sens.loc[rows.path, "tableRisk"].to_numpy()
    features = extract_features(rows.path.tolist())
    grouped = StratifiedGroupKFold(n_splits=3, shuffle=True, random_state=SEED)
    for fold, (fit, held) in enumerate(grouped.split(features, rows.subclass, rows.group), 1):
        if set(rows.group.iloc[fit]) & set(rows.group.iloc[held]):
            raise ValueError("Overlapping fruit/source groups")
        rows.loc[held, "fold"] = fold
        for col, target in (("rot", rows.subclass.eq("rot_defect")), ("defect", rows.label)):
            base = make_pipeline(StandardScaler(), LogisticRegression(C=0.1, max_iter=2000))
            base.fit(features[fit], target.iloc[fit])
            rows.loc[held, col] = base.predict_proba(features[held])[:, 1]
    rows["fold"] = rows["fold"].astype(int)
    rows[["path","subclass","label","group","fold","rot","defect","tableRisk"]].to_csv(
        TRAIN_FILE, index=False, compression={"method":"gzip", "mtime":0})
    print(rows.groupby(["fold","subclass"]).size().to_string(), flush=True)


def inputs(frame):
    visual = frame[["rot","defect"]].to_numpy()
    table = frame.tableRisk.to_numpy(dtype=float)
    if not np.isfinite(visual).all() or (visual < 0).any() or (visual > 1).any():
        raise ValueError("Invalid visual score")
    if np.isinf(table).any() or np.any(table < 0) or np.any(table > 1):
        raise ValueError("Invalid table score")
    return np.column_stack([visual, np.where(np.isnan(table), 0.5, table), np.isnan(table)])


def display_scores(margins):
    return np.clip(100 * expit(margins), 1e-10, 100 - 1e-10)


def fit(browser_path):
    train = pd.read_csv(TRAIN_FILE)
    manifest = load_manifest()
    checked = manifest.loc[manifest.split.eq("train"), ["path","subclass","label","group"]].reset_index(drop=True)
    if not checked.equals(train[checked.columns]):
        raise ValueError("Training cache must contain the current training manifest in matching order")
    rows = manifest.loc[manifest.split.ne("train"), ["split","path","subclass","label"]].copy()
    browser = records(browser_path)
    if set(browser.index) != set(rows.path):
        raise ValueError("Browser results must cover exactly validation and test")
    browser = browser.loc[rows.path, ["rot","defect","tableRisk"]]
    if browser_path != BROWSER_FILE:
        raw = browser_path.read_bytes()
        BROWSER_FILE.write_bytes(raw if browser_path.suffix == ".gz" else gzip.compress(raw, mtime=0))
    # Read back the exact bundled inputs so a rebuild reproduces the distributed results.
    rows = rows.join(records(BROWSER_FILE), on="path", validate="one_to_one")
    va, te = (rows.split.eq(name).to_numpy() for name in ("val","test"))
    y = rows.label.to_numpy()
    train_x = inputs(train)
    scaler = StandardScaler().fit(train_x)
    fit_x, out_x = scaler.transform(train_x), scaler.transform(inputs(rows))
    models, predictions = [], []
    for key, name in zip(KEYS,NAMES,strict=True):
        spec = {"id":key,"name":name,"range":[0,100],"mean":scaler.mean_.tolist(),"scale":scaler.scale_.tolist()}
        if key == "svm":
            model = SVC(kernel="rbf", C=1.0, gamma="scale").fit(fit_x,train.label)
            spec.update(support=model.support_vectors_.tolist(), dual=model.dual_coef_[0].tolist(),
                        gamma=float(model._gamma))
            margin = model.decision_function(out_x)
        else:
            poly = PolynomialFeatures(degree=2 if key == "quadratic" else 1, include_bias=False)
            model = LogisticRegression(C=0.1, max_iter=2000).fit(poly.fit_transform(fit_x),train.label)
            spec.update(coef=model.coef_[0].tolist(), powers=poly.powers_.tolist())
            margin = model.decision_function(poly.transform(out_x))
        scores = display_scores(margin)
        threshold = round(100 * validation_threshold(y[va], scores[va] / 100),1)
        spec.update(intercept=float(model.intercept_[0]), defaultThreshold=threshold,
                    auc=float(roc_auc_score(y[te],scores[te])),validationAuc=float(roc_auc_score(y[va],scores[va])))
        predictions.append(scores)
        models.append(spec)
    matrix = np.stack(predictions, axis=1)
    def collection(mask):
        result = []
        for (_,row), scores in zip(rows.loc[mask].iterrows(),matrix[mask],strict=True):
            result.append({"id": row.path.removeprefix("data/images/"),"path":row.path,"subclass":row.subclass,
                           "label":int(row.label),"rot":row.rot,"defect":row.defect,
                           "tableRisk":None if pd.isna(row.tableRisk) else row.tableRisk,"scores":scores.tolist()})
        return result
    bundle = {"schemaVersion":1,"positive":"visible_surface_defect","inputOrder":RAW_KEYS,
              "defaultModel":"linear","scoreUnit":"risk_index_0_100","counts":{
                  "train":len(train),"validation":int(va.sum()),"test":int(te.sum())},
              "models":models,"validation":collection(va),"test":collection(te)}
    out = WEB / "quality-models.json"
    pending = out.with_suffix(".tmp")
    pending.write_text(json.dumps(bundle,ensure_ascii=False,allow_nan=False,separators=(",",":"))+"\n")
    # Use the deployable scorer itself for published operating-point cutoffs. This also checks
    # every JS score against its independent sklearn reference, including the exported SVM.
    check = subprocess.run(["node", str(HERE / "verify_quality_risk.mjs"), str(pending), "--emit"],
                           stdout=subprocess.PIPE, text=True, check=True)
    js_scores = json.loads(check.stdout)
    for split, mask in (("validation", va), ("test", te)):
        matrix[mask] = js_scores[split]
        for entry, values in zip(bundle[split], js_scores[split], strict=True):
            entry["scores"] = values
    for i, spec in enumerate(models):
        spec["auc"] = float(roc_auc_score(y[te], matrix[te, i]))
        spec["validationAuc"] = float(roc_auc_score(y[va], matrix[va, i]))
        spec["defaultThreshold"] = round(100 * validation_threshold(y[va], matrix[va, i] / 100), 1)
    pending.write_text(json.dumps(bundle,ensure_ascii=False,allow_nan=False,separators=(",",":"))+"\n")
    pending.replace(out)
    print("Manifest SHA256", hashlib.sha256(MANIFEST.read_bytes()).hexdigest())
    for i,m in enumerate(models):
        def counts(mask):
            pred = matrix[mask,i] >= m["defaultThreshold"]
            return {"tp":int((pred & (y[mask]==1)).sum()),"fp":int((pred & (y[mask]==0)).sum()),
                    "fn":int((~pred & (y[mask]==1)).sum()),"tn":int((~pred & (y[mask]==0)).sum())}
        print(m["id"],m["defaultThreshold"],m["validationAuc"],m["auc"],counts(va),counts(te))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command",required=True)
    commands.add_parser("prepare").add_argument("sensory",type=Path)
    commands.add_parser("fit").add_argument("--browser-signals",type=Path,default=BROWSER_FILE)
    args = parser.parse_args()
    if args.command == "prepare":
        prepare(args.sensory)
    else:
        fit(args.browser_signals)
