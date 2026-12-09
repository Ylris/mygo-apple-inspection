"""用首次课程汇报 analysis.py 的 Mann–Whitney 实现复核三个留出批次。"""
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[1]


def mw_auc(yt, s):
    pos, neg = s[yt == 1], s[yt == 0]
    U = stats.mannwhitneyu(pos, neg, alternative="two-sided").statistic
    return U, U / (len(pos) * len(neg))


if __name__ == "__main__":
    batches = {
        "照片可见腐烂": "08-mygo应用与汇报/model/rot_test_predictions.csv",
        "转台整果外观缺陷": "04-整果验证/results/test_per_fruit.csv",
        "FruitNet 外观等级": "07-整果误拦分析/FruitNet配对结果/逐果比较.csv",
    }
    for name, path in batches.items():
        rows = pd.read_csv(ROOT / path)
        labels, scores = rows.label.to_numpy(), rows.score.to_numpy()
        pairs_won, auc = mw_auc(labels, scores)
        np.testing.assert_allclose(auc, roc_auc_score(labels, scores))
        positives = int(labels.sum())
        pairs = positives * (len(labels) - positives)
        print(f"{name}  {len(rows)} 条记录  {pairs_won:g}/{pairs} 对  AUC {auc:.6f}")
