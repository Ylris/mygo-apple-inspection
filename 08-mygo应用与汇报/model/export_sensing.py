"""Refit Stage 05 estimators, validate against held-out records, and export for offline use."""
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from scipy.interpolate import PPoly
from scipy.spatial import ConvexHull
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, roc_auc_score
from sklearn.model_selection import KFold, cross_val_predict, train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[2]
STAGE = ROOT / "05-甜度与脆度研究"
TABLE_DIR = STAGE / "原表对照"
WEB = Path(__file__).resolve().parents[1] / "web"
sys.path.insert(0, str(TABLE_DIR))
from evaluate_table import HIDDEN, SEED, classifier, regressor  # noqa: E402


def size_model(fitted):
    spline, scaler, ridge = fitted.steps[0][1], fitted.steps[1][1], fitted.steps[2][1]
    basis = spline.bsplines_[0]
    breaks = basis.t[basis.k:-basis.k]
    intervals = np.searchsorted(basis.t, breaks[:-1], side="right") - 1
    coefficients = ridge.coef_ / scaler.scale_
    constant = ridge.intercept_ - coefficients @ scaler.mean_
    outputs = []
    for weights, intercept in zip(coefficients, constant):
        piecewise = PPoly.from_spline((basis.t, weights, basis.k))
        poly = piecewise.c[:, intervals].T.copy()
        poly[:, -1] += intercept
        outputs.append(poly.tolist())
    return {"breaks": breaks.tolist(), "coefficients": outputs}


def quality_table():
    table = pd.read_csv(TABLE_DIR / "apple_quality.csv")
    table = table[table.Quality.isin(["bad", "good"])].set_index("A_id")
    train, test = train_test_split(table, test_size=.2, random_state=SEED, stratify=table.Quality)
    fitting = regressor().fit(train[["Size"]], train[HIDDEN])
    estimated = fitting.predict(test[["Size"]])
    quality = classifier().fit(train[["Size", *HIDDEN]].to_numpy(), train.Quality.eq("bad"))
    scores = quality.predict_proba(np.column_stack([test.Size, estimated]))[:, 1]
    heldout = pd.read_csv(TABLE_DIR / "留出样本预测.csv").set_index("A_id")
    np.testing.assert_array_equal(test.index, heldout.index)
    np.testing.assert_allclose(scores, heldout["实值训练再代入估计"], atol=1e-12, rtol=0)
    np.testing.assert_allclose(estimated, heldout[["estimated_Sweetness", "estimated_Crunchiness"]], atol=1e-12, rtol=0)
    quality_auc = roc_auc_score(test.Quality.eq("bad"), scores)
    np.testing.assert_allclose(quality_auc, 0.6429290183063644, atol=1e-12, rtol=0)

    powers, scaler, logistic = (step[1] for step in quality.steps)
    weights = logistic.coef_[0] / scaler.scale_
    intercept = logistic.intercept_[0] - weights @ scaler.mean_
    lo, p10, p90, hi = np.quantile(train.Size, [0, .1, .9, 1])
    rows = []
    for pos, (fruit_id, row) in enumerate(test.iterrows()):
        rows.append(dict(id=int(fruit_id), size=row.Size,
                         actualSweetness=row.Sweetness, actualCrunchiness=row.Crunchiness,
                         sweetness=estimated[pos, 0], crunchiness=estimated[pos, 1],
                         label=int(row.Quality == "bad"), score=scores[pos]))
    return {
        "calibration": dict(widthLow=.35, widthHigh=.75, sizeP10=p10, sizeP90=p90, sizeMin=lo, sizeMax=hi),
        "sizeSpline": size_model(fitting),
        "classifier": dict(powers=powers.powers_.tolist(), weights=weights.tolist(), intercept=intercept),
        "sweetnessDistribution": sorted(train.Sweetness.tolist()),
        "holdout": rows,
        "evaluation": dict(tableAuc=quality_auc, tableTestN=len(test), tableTrainN=len(train),
                           tableAccuracy=float(np.mean((scores >= .5) == test.Quality.eq("bad"))))
    }


def colour_model():
    ref = pd.read_csv(STAGE / "数据/apple_reference.csv").set_index("apple_id")
    lab = ref[["mean_L_star", "mean_a_star", "mean_b_star"]].to_numpy()
    ssc = ref[["ssc_reading_1_brix", "ssc_reading_2_brix"]].mean(axis=1).to_numpy()
    np.testing.assert_allclose(ssc, ref.ssc_mean_brix)
    model = make_pipeline(StandardScaler(), Ridge(alpha=1))
    splits = KFold(n_splits=5, shuffle=True, random_state=SEED)
    oof = cross_val_predict(model, lab, ssc, cv=splits)
    previous = pd.read_csv(STAGE / "结果/糖度逐果折外预测.csv").set_index("apple_id").loc[ref.index]
    np.testing.assert_allclose(oof, previous["两处平均色度_Lab"], atol=1e-12, rtol=0)

    scaler, ridge = (step[1] for step in model.fit(lab, ssc).steps)
    weights = ridge.coef_ / scaler.scale_
    intercept = ridge.intercept_ - weights @ scaler.mean_
    # A convex hull excludes unsupported combinations even within the three marginal ranges.
    hull = ConvexHull(lab)
    reference = dict(id=int(ref.index[0]), L=lab[0, 0], a=lab[0, 1], b=lab[0, 2],
                     ssc=ssc[0], predictedSsc=float(model.predict(lab[:1])[0]), oofSsc=float(oof[0]))
    colour = dict(weights=weights.tolist(), intercept=intercept, hull=hull.equations.tolist(),
                  sscDistribution=sorted(ssc.tolist()), n=len(ref))
    return colour, reference, mean_absolute_error(ssc, oof)


if __name__ == "__main__":
    result = quality_table()
    result["colour"], result["reference"], mae = colour_model()
    result["evaluation"].update(sscOofMae=mae, sscFruitN=result["colour"]["n"])
    dest = WEB / "sensing-model.json"
    dest.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n")
    print(dest, result["evaluation"], result["calibration"], result["reference"])
