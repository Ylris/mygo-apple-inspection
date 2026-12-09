"""Evaluate ROI colours against independently measured fruit labels."""
import argparse
from pathlib import Path
import cv2
import numpy as np
import pandas as pd
from PIL import Image, ImageOps
from sklearn.dummy import DummyRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

TARGETS = {
    "ssc": ["ssc_reading_1_brix", "ssc_reading_2_brix"],
    "firmness": ["firmness_1_N", "firmness_2_N"],
    "sweetness": ["sensory_sweetness_1_9"],
    "crispness": ["sensory_crispness_1_9"],
}


def colour_features(image_path, mask_path):
    with Image.open(image_path) as source:
        pixels = np.asarray(ImageOps.exif_transpose(source).convert("RGB"), dtype=np.float32) / 255
    with Image.open(mask_path) as source:
        mask = np.array(ImageOps.exif_transpose(source).convert("L")) > 127
    if pixels.shape[:2] != mask.shape or not mask.any():
        raise ValueError(f"请检查掩膜尺寸和有效果面像素：{mask_path}")
    lab = cv2.cvtColor(pixels, cv2.COLOR_RGB2Lab)
    return np.median(lab[mask], axis=0)


def evaluate(folder, target, grouping):
    fruit = pd.read_csv(folder / "苹果实测.csv", dtype={"fruit_id": str, "batch_id": str})
    views = pd.read_csv(folder / "视图.csv", dtype={"fruit_id": str})
    if fruit.empty or views.empty:
        raise ValueError("采集表为空。请填写实测数据、照片和果面掩膜后再评估。")
    if fruit.fruit_id.isna().any() or fruit.fruit_id.duplicated().any():
        raise ValueError("苹果实测表每颗果需要一个唯一编号")
    if not set(views.fruit_id).issubset(fruit.fruit_id) or views.image_path.duplicated().any():
        raise ValueError("请检查视图编号是否已有对应苹果，及照片路径是否重复")
    fields = TARGETS[target]
    y_values = fruit[fields].apply(pd.to_numeric, errors="raise")
    if not np.isfinite(y_values.dropna().to_numpy()).all():
        raise ValueError("标签包含非有限数值")
    if target in {"sweetness", "crispness"} and ((y_values < 1) | (y_values > 9)).any().any():
        raise ValueError("感官评分的范围为 1 至 9")
    fruit = fruit.assign(target=y_values.mean(axis=1, skipna=False))
    labelled = fruit.dropna(subset=["target"])
    matched = views.merge(labelled[["fruit_id"]], on="fruit_id", validate="many_to_one")
    if matched.empty:
        raise ValueError("缺少同时具有完整实测目标和照片的苹果")
    features = [colour_features(folder / v.image_path, folder / v.mask_path) for v in matched.itertuples()]
    colours = pd.DataFrame(features, columns=["L", "a", "b"]).assign(fruit_id=matched.fruit_id.to_numpy())
    rows = labelled.merge(colours.groupby("fruit_id", as_index=False).mean(), on="fruit_id", validate="one_to_one")
    groups = rows[grouping]
    if groups.isna().any() or groups.nunique() < 2:
        raise ValueError("交叉验证至少需要两个完整的独立分组")
    x, y = rows[["L", "a", "b"]].to_numpy(), rows.target.to_numpy()
    out = rows[["fruit_id", "batch_id", "target"]].copy()
    for col in ["training_mean", "photo_colour"]:
        out[col] = np.nan
    for n, (tr, te) in enumerate(GroupKFold(min(5, groups.nunique())).split(x, y, groups), 1):
        for col, reg in (("training_mean", DummyRegressor()), ("photo_colour", make_pipeline(StandardScaler(), Ridge()))):
            out.loc[te, col] = reg.fit(x[tr], y[tr]).predict(x[te])
        out.loc[te, "fold"] = n
    print(f"纳入 {len(out)}/{len(fruit)} 颗苹果，以 {grouping} 分组")
    for col in ["training_mean", "photo_colour"]:
        print(col, "MAE", round(mean_absolute_error(y, out[col]), 4),
              "RMSE", round(root_mean_squared_error(y, out[col]), 4))
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=Path(__file__).resolve().parent / "采集")
    parser.add_argument("--target", choices=list(TARGETS), required=True)
    parser.add_argument("--group", choices=["fruit_id", "batch_id"], default="fruit_id")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = evaluate(args.folder, args.target, args.group)
    except (ValueError, FileNotFoundError) as exc:
        parser.exit(2, f"{exc}\n")
    result.to_csv(args.out, index=False)
