"""Size-only soft sensing on the public Apple Quality table."""
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import accuracy_score, mean_absolute_error, r2_score, roc_auc_score
from sklearn.model_selection import KFold, cross_val_predict, train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import PolynomialFeatures, SplineTransformer, StandardScaler

HERE = Path(__file__).resolve().parent
SEED = 20261209
HIDDEN = ["Sweetness", "Crunchiness"]


def regressor():
    return make_pipeline(SplineTransformer(n_knots=5, degree=3), StandardScaler(), Ridge(alpha=1.0))


def classifier():
    return make_pipeline(PolynomialFeatures(degree=2, include_bias=False),
                         StandardScaler(), LogisticRegression(max_iter=2000))


def run():
    table = pd.read_csv(HERE / "apple_quality.csv")
    table = table[table.Quality.isin(["bad", "good"])].set_index("A_id")
    assert table.index.is_unique and len(table) == 4000
    train, test = train_test_split(table, test_size=0.2, random_state=SEED, stratify=table.Quality)
    size_train, size_test = train[["Size"]], test[["Size"]]
    hidden_train, hidden_test = train[HIDDEN], test[HIDDEN]
    is_bad = train.Quality.eq("bad")
    true_bad = test.Quality.eq("bad")

    estimated = regressor().fit(size_train, hidden_train).predict(size_test)
    oof = cross_val_predict(regressor(), size_train, hidden_train,
                            cv=KFold(n_splits=5, shuffle=True, random_state=SEED))
    details = test[["Quality", "Size", *HIDDEN]].copy()
    regression = []
    for i, name in enumerate(HIDDEN):
        y = hidden_test[name].to_numpy()
        for method, pred in [("训练集均值", np.full(len(y), hidden_train[name].mean())),
                             ("Size样条回归", estimated[:, i])]:
            regression.append([name, method, mean_absolute_error(y, pred), r2_score(y, pred)])
        details["estimated_" + name] = estimated[:, i]

    x_real = np.column_stack([size_train, hidden_train])
    x_measured = np.column_stack([size_test, hidden_test])
    x_estimated = np.column_stack([size_test, estimated])
    fitted_true = classifier().fit(x_real, is_bad)
    methods = {
        "直接用Size": classifier().fit(size_train, is_bad).predict_proba(size_test)[:, 1],
        "实值训练再代入估计": fitted_true.predict_proba(x_estimated)[:, 1],
        "用折外估计训练再代入估计": classifier().fit(np.column_stack([size_train, oof]), is_bad)
                                   .predict_proba(x_estimated)[:, 1],
        "三列都可观察的参照": fitted_true.predict_proba(x_measured)[:, 1],
    }
    classification = []
    for method, scores in methods.items():
        classification.append([method, len(test), roc_auc_score(true_bad, scores),
                               accuracy_score(true_bad, scores >= 0.5)])
        details[method] = scores
    pd.DataFrame(regression, columns=["target", "method", "MAE", "R2"]).to_csv(
        HERE / "回归结果.csv", index=False)
    pd.DataFrame(classification, columns=["输入方法", "测试数", "AUC", "准确率"]).to_csv(
        HERE / "品质分类对照.csv", index=False)
    details.to_csv(HERE / "留出样本预测.csv")


if __name__ == "__main__":
    run()
