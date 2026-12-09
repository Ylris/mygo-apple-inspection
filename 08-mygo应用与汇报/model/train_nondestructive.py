"""Build fold-isolated soft-sensor predictions and Bad-risk scores for the app."""
import hashlib
import json
from pathlib import Path
from runpy import run_path
from tempfile import NamedTemporaryFile

import numpy as np
import pandas as pd
from scipy.special import expit
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix, mean_absolute_error, r2_score, roc_auc_score
from sklearn.model_selection import KFold, StratifiedKFold, cross_val_predict, train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import PolynomialFeatures, StandardScaler
from sklearn.svm import SVC

STAGE = Path(__file__).resolve().parents[1]
ROOT = STAGE.parent
SOURCE = ROOT / "00-项目规划/首次汇报复现/apple_quality.csv"
OUTPUT = STAGE / "web/nondestructive-models.json"
# Reuse the course project's spline-ridge regression recipe exactly.
regressor = run_path(str(ROOT / "05-甜度与脆度研究/原表对照/evaluate_table.py"))["regressor"]
IDS = ["linear", "quadratic", "svm"]
NAMES = ["线性逻辑回归", "二次逻辑回归", "RBF-SVM"]
SEED = 42


def classifiers():
    return [
        make_pipeline(StandardScaler(), LogisticRegression(C=1.0, max_iter=5000)),
        make_pipeline(StandardScaler(), PolynomialFeatures(degree=2, include_bias=False),
                      StandardScaler(), LogisticRegression(C=1.0, max_iter=10000)),
        make_pipeline(StandardScaler(), SVC(C=100, gamma=0.1, kernel="rbf")),
    ]


def risks(x_train, hidden_oof, y_train, x_eval, hidden_eval):
    x1 = np.column_stack((x_train, hidden_oof))
    x2 = np.column_stack((x_eval, hidden_eval))
    scores = []
    for clf in classifiers():
        clf.fit(x1, y_train)
        # For LR expit(margin) is the fitted risk. SVM uses a monotone display scale.
        scores.append(100 * expit(clf.decision_function(x2)))
    return np.column_stack(scores)


def fit_two_stages(x, hidden, y, train, test):
    tr, te = x[train], x[test]
    stratum = y[train]
    hidden_oof = np.empty((len(train), 2))
    risk_oof = np.empty((len(train), 3))
    fold_ids = np.empty(len(train), dtype=int)
    outer = StratifiedKFold(n_splits=5, shuffle=True, random_state=SEED)
    for fold, (a, b) in enumerate(outer.split(tr, stratum)):
        # The outer assessment fold is invisible to every sensory fit used in
        # either the classifier's features or the held-out assessment features.
        inner = KFold(n_splits=5, shuffle=True, random_state=SEED)
        inner_oof = cross_val_predict(regressor(), tr[a], hidden[train[a]], cv=inner)
        held = regressor().fit(tr[a], hidden[train[a]]).predict(tr[b])
        hidden_oof[b] = held
        risk_oof[b] = risks(tr[a], inner_oof, stratum[a], tr[b], held)
        fold_ids[b] = fold + 1
    # Train the final classifier with out-of-fold features. Fresh estimates for
    # the 800 reserved rows use a regressor trained on all 3,200 training rows.
    test_hidden = regressor().fit(tr, hidden[train]).predict(te)
    test_risk = risks(tr, hidden_oof, stratum, te, test_hidden)
    return hidden_oof, risk_oof, test_hidden, test_risk, fold_ids


def select_cutoff(y, scores):
    # Work with integers to compare Youden J ties without floating-point noise.
    positives, negatives = int(y.sum()), int(len(y)-y.sum())
    candidates = []
    for step in range(1001):
        referred = scores >= step/10
        tp = np.count_nonzero(referred & (y == 1))
        fp = np.count_nonzero(referred & (y == 0))
        candidates.append(((int(tp)*negatives - int(fp)*positives, -int(fp)), step))
    best = max(r for r, _ in candidates)
    choices = [step for r, step in candidates if r == best]
    return choices[(len(choices)-1)//2] / 10


def counts(y, scores, cutoff):
    tn, fp, fn, tp = confusion_matrix(y, scores >= cutoff, labels=[0, 1]).ravel().tolist()
    return dict(tn=tn, fp=fp, fn=fn, tp=tp)


def records(ids, x, actual, y, estimated, scores, folds=None):
    rows = []
    for i, num in enumerate(ids):
        row = dict(id=int(num), label=int(y[i]), scores=scores[i].tolist(),
                   size=float(x[i, 0]), weight=float(x[i, 1]),
                   sweetness=float(estimated[i, 0]), crunchiness=float(estimated[i, 1]),
                   actualSweetness=float(actual[i, 0]), actualCrunchiness=float(actual[i, 1]))
        if folds is not None:
            row["fold"] = int(folds[i])
        rows.append(row)
    return sorted(rows, key=lambda r: r["id"])


def main():
    frame = pd.read_csv(SOURCE).dropna()
    if (len(frame) != 4000 or not frame.A_id.is_unique
            or set(frame.Quality) != {"bad", "good"}):
        raise ValueError("Apple Quality source has changed; inspect its IDs and labels.")
    y = frame.Quality.eq("bad").to_numpy(dtype=int)
    x = frame[["Size","Weight"]].to_numpy(dtype=float)
    hidden = frame[["Sweetness","Crunchiness"]].to_numpy(dtype=float)
    ids = frame.A_id.to_numpy(dtype=int)
    train, test = train_test_split(np.arange(len(frame)), test_size=.2, stratify=y, random_state=SEED)
    if (len(train),len(test),int(y[train].sum()),int(y[test].sum())) != (3200,800,1597,399):
        raise ValueError("The original stratified split does not match.")
    h1, z1, h2, z2, folds = fit_two_stages(x, hidden, y, train, test)
    models = []
    for j, model_id in enumerate(IDS):
        cut = select_cutoff(y[train], z1[:,j])
        models.append(dict(id=model_id, name=NAMES[j], defaultThreshold=cut,
                           validationAuc=roc_auc_score(y[train], z1[:,j]),
                           auc=roc_auc_score(y[test], z2[:,j]),
                           validationCounts=counts(y[train], z1[:,j], cut),
                           testCounts=counts(y[test], z2[:,j], cut)))
    metrics = {}
    for j, name in enumerate(("sweetness","crunchiness")):
        metrics[name+"MAE"] = mean_absolute_error(hidden[test,j],h2[:,j])
        metrics[name+"R2"] = r2_score(hidden[test,j],h2[:,j])
        metrics[name+"TrainingMeanBaselineMAE"] = mean_absolute_error(
            hidden[test,j], np.full(len(test),hidden[train,j].mean()))
    train_rows = records(ids[train],x[train],hidden[train],y[train],h1,z1,folds)
    test_rows = records(ids[test],x[test],hidden[test],y[test],h2,z2)
    saved = json.loads((STAGE/"web/original-models.json").read_text())
    if {r["id"]:r["label"] for r in saved["rows"]} != {r["id"]:r["label"] for r in test_rows}:
        raise ValueError("Held-out A_id/labels differ from the original app's archived records.")
    data = dict(models=models, defaultModel="linear", metrics=metrics,
                counts=dict(train=len(train),validation=len(train),test=len(test)),
                seed=SEED, source="Apple Quality", sourceSha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
                train=train_rows,test=test_rows,
                validation=[{k:r[k] for k in ("id","label","scores","fold")} for r in train_rows])
    with NamedTemporaryFile("w",encoding="utf-8",dir=OUTPUT.parent,delete=False) as temp:
        json.dump(data,temp,separators=(",",":"),ensure_ascii=False,allow_nan=False)
        temp.write("\n")
        temp_path = Path(temp.name)
    temp_path.chmod(0o644)
    temp_path.replace(OUTPUT)
    print(json.dumps(dict(models=models, metrics=metrics),indent=2,ensure_ascii=False))


if __name__ == "__main__":
    main()
