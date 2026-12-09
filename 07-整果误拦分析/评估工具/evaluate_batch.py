"""Paired evaluation of two pre-locked rules on eight identical views per fruit."""
import argparse
import csv
import json
from pathlib import Path
import re
import sys
import tempfile
import unicodedata
from urllib.parse import unquote

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
STAGE = HERE.parent
PREVIOUS = STAGE.parent / "04-整果验证"
sys.path.insert(0, str(PREVIOUS))
from evaluate_fruits import (config_fingerprint, digest, load_manifest, load_predictor,
                             score_set, summary, write_csv, write_json)
from audit_overlap import pairs

BASELINE = 0.962
CANDIDATE = 0.929


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def normalize(value):
    value = unicodedata.normalize("NFKC", unquote(value)).casefold()
    return re.sub(r"[^\w]+", "-", value.replace("_", "-")).strip("-")


def fruit360_class(value):
    text = unquote(value).casefold().replace("_", "-")
    if "fruits-360" not in text and "f360" not in text:
        return None
    pattern = r"(?:f360[-/: ]|/(?:training|test|validation|meta)/)(apple[\w -]*?)" \
              r"(?=[/;#?]|\s+r\d|$)"
    match = re.search(pattern, text)
    if match:
        return normalize(re.sub(r"[- ]r\d+$", "", match.group(1)))
    return None


def video_signature(path):
    # Stage 04's unscored, fixed sampling and white-margin normalization.
    return np.stack([cv2.resize(frame, (24, 24), interpolation=cv2.INTER_AREA)
                     for _, frame in pairs(path)]).astype(np.int16)


def looks_reencoded(left, right):
    # Require independent sampled views on both sides, avoiding a shared still frame.
    for flip in (False, True):
        r = right[:, :, ::-1, :] if flip else right
        for k in range(4):
            orientation = np.rot90(r, k, axes=(1, 2))
            distance = np.abs(left[:, None] - orientation[None, :]).mean(axis=(2, 3, 4))
            matches = list(zip(*np.where(distance <= 2.0)))
            if any(a != c and b != d and
                   np.abs(left[a] - left[c]).mean() > 3 and
                   np.abs(right[b] - right[d]).mean() > 3
                   for i, (a, b) in enumerate(matches) for c, d in matches[i + 1:]):
                return True
    return False


def verify_locks():
    lock = json.loads((PREVIOUS / "results/threshold_lock.json").read_text())
    replay = json.loads((STAGE / "回放指标.json").read_text())
    if lock["threshold"] != BASELINE or config_fingerprint() != lock["fingerprints"]:
        raise ValueError("模型、抽帧、评估代码或基线阈值已偏离阶段 04 锁定版本。")
    if (replay["最高分"]["threshold"], replay["第二高分"]["threshold"]) != (BASELINE, CANDIDATE):
        raise ValueError("阶段 07 的两条门槛与预先约定不一致。")
    return lock["fingerprints"]


def history():
    ids, hashes, sources, classes, videos = set(), set(), set(), set(), {}
    paths = (PREVIOUS / "公开资料/objects.csv", PREVIOUS / "公开转动序列.csv",
             PREVIOUS / "整果评估清单.csv")
    for manifest in paths:
        for row in read_csv(manifest):
            path = (manifest.parent / row["media"]).resolve()
            ids.add(normalize(row["fruit_id"]))
            sources.add(row["source"].strip())
            key = fruit360_class(row["source"]) or fruit360_class(row["fruit_id"])
            if key:
                classes.add(key)
            if path not in videos:
                hashes.add(digest(path))
                videos[path] = row["fruit_id"]
    # Include immutable hashes saved when the historical models originally ran.
    for path in (PREVIOUS / "results").glob("*_per_fruit.csv"):
        for row in read_csv(path):
            hashes.add(row["media_sha256"])
            ids.add(normalize(row["fruit_id"]))
    return ids, hashes, sources, classes, videos


def validate_batch(manifest):
    rows = load_manifest(manifest)
    extras = read_csv(manifest)
    if not rows or any(r["split"] != "test" for r in rows) or {r["label"] for r in rows} != {"0","1"}:
        raise ValueError("新批次须只含 test，且包含两类独立参考标签。")
    ids, hashes, sources, classes, videos = history()
    batch_ids = set()
    for row, extra in zip(rows, extras, strict=True):
        key = str(extra.get("object_key") or "").strip()
        batch = str(extra.get("batch_id") or "").strip()
        if not normalize(key) or not batch:
            raise ValueError("每条记录需要来源内可核对的 object_key 和采集批次 batch_id。")
        if normalize(key) in ids or normalize(row["fruit_id"]) in ids or row["hash"] in hashes:
            raise ValueError(f"{row['fruit_id']} 与阶段 04 或本批次已有对象编号、对象键或媒体哈希重复。")
        source_class = fruit360_class(row["source"]) or fruit360_class(key) or fruit360_class(row["fruit_id"])
        if row["source"] in sources or (source_class and source_class in classes):
            raise ValueError(f"{row['fruit_id']} 与阶段 04 或本批次重复使用 Fruits-360 对象来源。")
        if source_class:
            classes.add(source_class)
        ids.update([normalize(key), normalize(row["fruit_id"])])
        hashes.add(row["hash"])
        batch_ids.add(batch)
        row.update(object_key=key, batch_id=batch)
    if len(batch_ids) != 1:
        raise ValueError("每次比较使用一个批次，请核对 batch_id。")
    signatures = [(name, video_signature(path)) for path, name in videos.items()]
    for row in rows:
        signature = video_signature(row["location"])
        for name, previous in signatures:
            if looks_reencoded(signature, previous):
                raise ValueError(f"疑似重编码或重复取景：{row['fruit_id']} 与 {name}；请复核后另取独立对象。")
        signatures.append((row["fruit_id"], signature))
    return rows


def compare(scores):
    paired = []
    for row in scores:
        values = json.loads(row["frame_scores"])
        seconds = json.loads(row["frame_seconds"])
        if len(values) != 8 or len(seconds) != 8 or len(set(seconds)) != 8 or not np.isfinite(values).all():
            raise ValueError(f"{row['fruit_id']} 缺少八个有效视角")
        order = sorted(range(8), key=values.__getitem__, reverse=True)
        a, b = order[:2]
        baseline, candidate = int(values[a] >= BASELINE), int(values[b] >= CANDIDATE)
        paired.append(dict(row, max_score=values[a], max_time_s=seconds[a], second_score=values[b],
                           second_time_s=seconds[b], baseline_review=baseline, candidate_review=candidate,
                           changed=int(baseline != candidate)))
    baseline = summary([dict(label=r["label"], score=r["max_score"]) for r in paired], BASELINE)
    candidate = summary([dict(label=r["label"], score=r["second_score"]) for r in paired], CANDIDATE)
    metrics = {
        "normal_n": baseline["tn"] + baseline["fp"], "defective_n": baseline["tp"] + baseline["fn"],
        "baseline": baseline, "candidate": candidate,
        "delta_fp": candidate["fp"] - baseline["fp"], "delta_fn": candidate["fn"] - baseline["fn"],
        "changed_objects": [r["fruit_id"] for r in paired if r["changed"]],
        "observed_criterion_met": candidate["fp"] < baseline["fp"] and candidate["tp"] >= baseline["tp"],
    }
    return paired, metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    new = sub.add_parser("evaluate", help="在新的已标注批次上比较锁定门槛")
    new.add_argument("manifest", type=Path)
    regression = sub.add_parser("regression", help="从阶段04测试媒体重新评分，仅作回归检查")
    for cmd in (new, regression):
        cmd.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    if args.out.exists():
        raise ValueError("结果目录已存在。请为本次运行提供新的 --out 路径。")
    fingerprints = verify_locks()
    is_new = args.mode == "evaluate"
    manifest = args.manifest.resolve() if is_new else PREVIOUS / "整果评估清单.csv"
    input_hash = digest(manifest)
    rows = validate_batch(manifest) if is_new else [r for r in load_manifest(manifest) if r["split"]=="test"]
    scored = score_set(rows, "test", load_predictor())
    for row, info in zip(scored, rows, strict=True):
        if digest(info["location"]) != info["hash"]:
            raise ValueError(f"{row['fruit_id']} 媒体在运行中被改动，请重新核对。")
        row.update(object_key=info.get("object_key",info["fruit_id"]),
                   batch_id=info.get("batch_id","stage04-historical"))
    if digest(manifest) != input_hash:
        raise ValueError("清单在评估过程中被改动。")
    paired, report = compare(scored)
    report.update(scope="新批次配对比较" if is_new else "阶段04历史回归测试",
                  batch_id=paired[0]["batch_id"], manifest_sha256=input_hash, fingerprints=fingerprints)
    if is_new:
        report["recommendation"] = "建议替换" if report["observed_criterion_met"] else "保留基线"
    else:
        expected = json.loads((STAGE / "回放指标.json").read_text())
        if report["baseline"] != expected["最高分"] or report["candidate"] != expected["第二高分"]:
            raise ValueError("回归结果与原始历史回放不一致。")
        actual = {r["fruit_id"]: r for r in paired}
        archived = read_csv(PREVIOUS / "results/test_per_fruit.csv")
        if set(actual) != {r["fruit_id"] for r in archived}:
            raise ValueError("历史编号与本次回归输出不一致。")
        for old in archived:
            row = actual[old["fruit_id"]]
            if (old["media_sha256"] != row["media_sha256"] or int(old["label"]) != row["label"]
                    or json.loads(old["frame_seconds"]) != json.loads(row["frame_seconds"])
                    or not np.allclose(json.loads(old["frame_scores"]), json.loads(row["frame_scores"]),
                                       rtol=1e-5, atol=1e-6)):
                raise ValueError(f"{row['fruit_id']} 的媒体、标签、取帧时点或分数与历史记录不一致。")
        report["recommendation"] = "历史回归检查，不产生替换建议"
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as work:
        pending = Path(work) / "results"
        pending.mkdir()
        write_csv(pending / "逐果比较.csv", paired)
        write_json(pending / "比较结果.json", report)
        pending.rename(args.out)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, FileNotFoundError) as error:
        raise SystemExit(str(error))
