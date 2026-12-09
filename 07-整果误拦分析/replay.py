"""Replay the two pre-specified fruit rules using the saved eight-frame scores."""
import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent / "04-整果验证"
sys.path.insert(0, str(PREVIOUS))
from evaluate_fruits import choose_threshold, summary


def load(split):
    with (PREVIOUS / "results" / f"{split}_per_fruit.csv").open() as source:
        rows = list(csv.DictReader(source))
    for row in rows:
        row["label"] = int(row["label"])
        row["scores"] = sorted(json.loads(row["frame_scores"]), reverse=True)
        assert len(row["scores"]) == 8 and row["scores"][0] == float(row["score"])
    return rows


def rank_scores(rows, rank):
    return [dict(label=row["label"], score=row["scores"][rank]) for row in rows]


def main():
    val, test = load("val"), load("test")
    assert {r["fruit_id"] for r in val}.isdisjoint(r["fruit_id"] for r in test)
    stats = {}
    for rank, rule in enumerate(["最高分", "第二高分"]):
        threshold = choose_threshold(rank_scores(val, rank))
        stats[rule] = summary(rank_scores(test, rank), threshold)
    baseline = stats["最高分"]["threshold"]
    assert stats["最高分"] == json.loads((PREVIOUS / "results/test_metrics.json").read_text())
    candidate = stats["第二高分"]["threshold"]
    (HERE / "回放指标.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n")
    with (HERE / "逐对象回放.csv").open("w", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(["对象", "标签", "最高分", "第二高分", "基线过线帧数", "最高分达原门槛", "第二高分达原门槛", "第二高分达验证门槛"])
        for row in test:
            first, second = row["scores"][:2]
            writer.writerow([row["fruit_id"], row["label"], first, second,
                             sum(v >= baseline for v in row["scores"]),
                             int(first >= baseline), int(second >= baseline), int(second >= candidate)])


if __name__ == "__main__":
    main()
