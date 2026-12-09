"""作者公开数据的独立回归对照：按果编号配对，在相同五折上评价。"""
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.cross_decomposition import PLSRegression
from sklearn.dummy import DummyRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, root_mean_squared_error, r2_score
from sklearn.model_selection import KFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "数据"
OUTPUT = ROOT / "结果"


def evaluate():
    ref = pd.read_csv(DATA / "apple_reference.csv").set_index("apple_id")
    spectra = pd.read_csv(DATA / "after_removal_equator.csv").set_index("apple_id")
    if not ref.index.is_unique or not spectra.index.is_unique:
        raise ValueError("每颗苹果需要唯一编号")
    if set(ref.index) != set(spectra.index):
        raise ValueError("光谱与参考测量的苹果编号不一致")
    spectra = spectra.loc[ref.index].to_numpy()
    y = ref[["ssc_reading_1_brix", "ssc_reading_2_brix"]].mean(axis=1).to_numpy()
    np.testing.assert_allclose(y, ref["ssc_mean_brix"])
    colour = ref[["mean_L_star", "mean_a_star", "mean_b_star"]].to_numpy()
    # 每颗苹果各自做标准正态变量变换 SNV，不依赖其他果或目标值。
    snv = (spectra - spectra.mean(axis=1, keepdims=True)) / spectra.std(axis=1, keepdims=True)
    inputs = {
        "训练果均值": (DummyRegressor(), colour),
        "两处平均色度_Lab": (make_pipeline(StandardScaler(), Ridge(alpha=1)), colour),
        "去袋赤道近红外": (PLSRegression(n_components=4, scale=False), snv),
    }
    predictions = pd.DataFrame({"apple_id": ref.index, "ssc_brix": y})
    splits = list(KFold(n_splits=5, shuffle=True, random_state=20261209).split(y))
    metrics = []
    for model_name, (model, x) in inputs.items():
        pred = np.full(len(y), np.nan)
        for fold, (train, test) in enumerate(splits, 1):
            model.fit(x[train], y[train])
            pred[test] = model.predict(x[test]).ravel()
            predictions.loc[test, "fold"] = fold
        predictions[model_name] = pred
        metrics.append({"model": model_name, "n_fruits": len(y), "MAE_brix": mean_absolute_error(y, pred),
                        "RMSE_brix": root_mean_squared_error(y, pred), "R2": r2_score(y, pred)})
    OUTPUT.mkdir(exist_ok=True)
    predictions["fold"] = predictions["fold"].astype(int)
    predictions.to_csv(OUTPUT / "糖度逐果折外预测.csv", index=False)
    results = pd.DataFrame(metrics)
    results.to_csv(OUTPUT / "糖度对照结果.csv", index=False)
    print(results.to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    print("实测 °Brix 范围：", (y.min(), y.max()))


if __name__ == "__main__":
    evaluate()
