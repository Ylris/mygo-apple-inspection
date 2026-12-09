"""Score a real rotating apple, lock a fruit-level threshold, or independently test it."""
import argparse
import csv
import hashlib
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
from model import HEAD, WEIGHTS, load_predictor
from screening import counts, judgement, video_frames

FIELDS = ("fruit_id", "split", "media", "start_s", "end_s", "label", "truth_source", "source")
RULE = "max(8 valid frames), >= threshold; validation maximizes Youden J, then fewer false positives and middle grid threshold"


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def config_fingerprint():
    return {name: digest(path) for name, path in [
        ("model_weights", WEIGHTS), ("model_head", HEAD), ("inference", ROOT/"model.py"),
        ("frame_selection", ROOT/"screening.py"), ("evaluation", Path(__file__)),
    ]}


def load_manifest(manifest):
    with manifest.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not set(FIELDS).issubset(reader.fieldnames or []):
            raise ValueError("清单缺少必要列，请使用 采集清单模板.csv。")
        rows = [{k: str(r[k] or "").strip() for k in FIELDS} for r in reader]
    seen_ids, seen_media = set(), set()
    for row in rows:
        uid, split = row["fruit_id"], row["split"]
        if not uid or uid in seen_ids:
            raise ValueError(f"缺少果实编号或重复录入同一果实：{uid}")
        if split not in ("demo", "val", "test"):
            raise ValueError(f"{uid} 的 split 须为 demo、val 或 test")
        if not row["source"]:
            raise ValueError(f"{uid} 缺少素材来源")
        if split == "demo":
            if row["label"]:
                raise ValueError(f"{uid} 为未标注演示，label 应为空")
        elif row["label"] not in ("0", "1") or not row["truth_source"]:
            raise ValueError(f"{uid} 的评价记录需要 0/1 真值及其依据")
        location = (manifest.parent / row["media"]).resolve()
        if not location.is_file():
            raise ValueError(f"{uid} 未找到媒体文件：{row['media']}")
        row["hash"] = digest(location)
        if row["hash"] in seen_media:
            raise ValueError("同一视频字节出现两次，请每颗苹果只保留一行")
        row["location"] = location
        seen_ids.add(uid)
        seen_media.add(row["hash"])
    return rows


def score_set(rows, split, predictor):
    selected = [r for r in rows if r["split"] == split]
    if not selected or (split != "demo" and {r["label"] for r in selected} != {"0", "1"}):
        raise ValueError(f"{split} 集缺少可评分样本，带标签的评估集需各含正常果和缺陷果")
    scores = []
    for row in selected:
        frames = video_frames(row["location"], float(row["start_s"] or 0), float(row["end_s"] or 0))
        values = predictor.predict_images([frame.image for frame in frames])
        peak = max(range(len(values)), key=values.__getitem__)
        if not all(math.isfinite(x) for x in values):
            raise ValueError(f"{row['fruit_id']} 的模型结果包含非有限分数")
        scores.append({
            "fruit_id": row["fruit_id"], "media": row["media"], "media_sha256": row["hash"],
            "source": row["source"], "truth_source": row["truth_source"], "split": split,
            "label": int(row["label"]) if row["label"] else "", "score": values[peak],
            "peak_seconds": frames[peak].seconds, "frames": len(frames),
            "frame_seconds": json.dumps([f.seconds for f in frames]), "frame_scores": json.dumps(values),
        })
    return scores


def summary(scores, threshold):
    tp, fn, fp, tn = counts(scores, threshold)
    return dict(fruits=len(scores), threshold=threshold, tp=tp, fn=fn, fp=fp, tn=tn,
                tpr=tp/(tp+fn), fpr=fp/(fp+tn))


def choose_threshold(scores):
    positives = sum(r["label"] for r in scores)
    negatives = len(scores) - positives
    choices = []
    for idx in range(1001):
        tp, _, fp, _ = counts(scores, idx/1000)
        # J times fixed class denominators, avoiding float ties between thresholds.
        choices.append(((tp*negatives-fp*positives, -fp), idx))
    top = max(rank for rank, _ in choices)
    tied = [idx for rank, idx in choices if rank == top]
    return tied[(len(tied)-1)//2] / 1000


def write_csv(path, rows):
    temp = path.with_suffix(".tmp")
    with temp.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    temp.replace(path)


def write_json(path, content):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(content, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("demo", "lock", "test"))
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--out", type=Path, default=HERE/"results")
    args = parser.parse_args()
    rows = load_manifest(args.manifest.resolve())
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    lock_path = out/"threshold_lock.json"
    if args.phase == "lock" and lock_path.exists():
        raise ValueError("此目录已有锁定阈值；新验证批次使用单独的 --out 目录")
    lock = None
    if args.phase == "test":
        if not lock_path.exists():
            raise ValueError("请先用独立验证果运行 lock")
        lock = json.loads(lock_path.read_text())
        if lock["fingerprints"] != config_fingerprint():
            raise ValueError("模型或抽帧程序与阈值锁定时不同")
        for r in rows:
            if r["split"] == "test" and (r["fruit_id"] in lock["validation_ids"] or r["hash"] in lock["validation_hashes"]):
                raise ValueError("测试果的编号或视频与用于锁定阈值的验证果重复")
    predictor = load_predictor()
    split = {"demo":"demo", "lock":"val", "test":"test"}[args.phase]
    scores = score_set(rows, split, predictor)
    if args.phase == "demo":
        threshold = predictor.threshold
    elif args.phase == "lock":
        threshold = choose_threshold(scores)
    else:
        threshold = float(lock["threshold"])
    for r in scores:
        r["threshold"] = threshold
        r["decision"] = judgement(r["score"], threshold)
    write_csv(out/f"{split}_per_fruit.csv", scores)
    if args.phase == "demo":
        print(f"{len(scores)} 条实拍序列已完成推理；图像阶段参考阈值 {threshold}。")
    else:
        metrics = summary(scores, threshold)
        write_json(out/f"{split}_metrics.json", metrics)
        print(json.dumps(metrics, ensure_ascii=False))
        if args.phase == "lock":
            write_json(lock_path, dict(rule=RULE, threshold=threshold, fingerprints=config_fingerprint(),
                                      validation_ids=[r["fruit_id"] for r in scores],
                                      validation_hashes=[r["media_sha256"] for r in scores]))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, FileNotFoundError) as e:
        raise SystemExit(str(e))
