"""Download, verify and split the real apple subset of Healthy-Defective-Fruits."""
import argparse
import csv
import hashlib
import json
import random
import shutil
import tempfile
import urllib.request
import zipfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2 as cv
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
REVISION = "967ef53c60e195fcda3d64cff90d28cacfc50540"
URL = f"https://codeload.github.com/luischuquim/Healthy-Defective-Fruits/zip/{REVISION}"
EXPECTED = {"fresh": 2500, "bruise_defect": 750, "scab_defect": 750, "rot_defect": 1000}
SEED = 20261209
# Conservative visual batches; multiple unknown fruits may share a batch.
FRESH_ENDS = (490, 934, 1390, 2071, 2500)


def unpack(archive):
    with zipfile.ZipFile(archive) as source:
        if source.comment.decode() != REVISION:
            raise ValueError("The source archive revision is different")
        extracted = Counter()
        for member in source.infolist():
            parts = Path(member.filename).parts
            if len(parts) != 5 or parts[1:3] != ("apple_images", "apple_real_images"):
                continue
            category, name = parts[-2:]
            if category not in EXPECTED or member.is_dir():
                continue
            target = DATA / "images" / category / name
            target.parent.mkdir(parents=True, exist_ok=True)
            # Reading the whole member also verifies the archive CRC.
            target.write_bytes(source.read(member))
            extracted[category] += 1
        if extracted != Counter(EXPECTED):
            raise ValueError(f"Unexpected source contents: {extracted}")


class Groups:
    def __init__(self, n):
        self.parents = list(range(n))

    def find(self, point):
        while self.parents[point] != point:
            self.parents[point] = self.parents[self.parents[point]]
            point = self.parents[point]
        return point

    def join(self, first, second):
        first, second = sorted((self.find(first), self.find(second)))
        self.parents[second] = first


def sift(gray):
    detector = cv.SIFT_create(nfeatures=130)
    keys, desc = detector.detectAndCompute(gray, None)
    if desc is None:
        return np.empty((0, 2), np.float32), np.empty((0, 128), np.float32)
    order = sorted(range(len(keys)), key=lambda k: keys[k].response, reverse=True)[:130]
    # RootSIFT improves the stability of matches under lighting changes.
    desc = desc[order]
    desc = np.sqrt(desc / np.maximum(1, desc.sum(axis=1, keepdims=True)))
    return np.float32([keys[i].pt for i in order]), desc


def inspect_photo(path):
    image = cv.imread(str(path))
    if image is None or image.shape != (256, 256, 3):
        raise ValueError(f"Invalid source image: {path}")
    digest = hashlib.sha256(image.tobytes()).hexdigest()
    if path.parent.name == "fresh":
        return digest, None
    gray = cv.cvtColor(image, cv.COLOR_BGR2GRAY)
    return digest, (sift(gray), sift(cv.flip(gray, 1)))


def geometric_match(query, target):
    points_q, desc_q = query
    points_t, desc_t = target
    if min(len(desc_q), len(desc_t)) < 8:
        return False
    pairs = cv.BFMatcher().knnMatch(desc_q, desc_t, k=2)
    best = [a for a, b in pairs if a.distance < 0.77 * b.distance]
    if len(best) < 8:
        return False
    src = np.float32([points_q[m.queryIdx] for m in best])
    dst = np.float32([points_t[m.trainIdx] for m in best])
    _, mask = cv.estimateAffinePartial2D(src, dst, method=cv.RANSAC, ransacReprojThreshold=3)
    if mask is None:
        return False
    keep = mask.ravel().astype(bool)
    if np.count_nonzero(keep) < max(8, 0.5 * len(best)):
        return False
    # Require spatially spread matches to avoid linking fruits by a logo or stem alone.
    return min(cv.contourArea(cv.convexHull(p[keep])) for p in (src, dst)) >= 1000


def merge_transforms(features, groups):
    indices = [i for i, info in enumerate(features) if info is not None and len(info[0][1]) >= 8]
    blocks = [features[i][0][1] for i in indices]
    owner = np.repeat(indices, [len(b) for b in blocks])
    matrix = np.concatenate(blocks)
    # FLANN retrieves plausible source photos, then geometric verification handles
    # scale, rotation, flipped inputs and crops with sufficient overlapping texture.
    index = cv.flann_Index(matrix, dict(algorithm=1, trees=4))
    matches = 0
    for i in indices:
        for query in features[i]:
            if len(query[1]) < 8:
                continue
            neighbors, _ = index.knnSearch(query[1][:70], 12, params={"checks":48})
            votes = Counter()
            for row in owner[neighbors]:
                votes.update(v for v in np.unique(row) if v != i)
            for j, count in votes.most_common(12):
                if count < 5 or groups.find(i) == groups.find(j):
                    continue
                if geometric_match(query, features[j][0]):
                    groups.join(i, int(j))
                    matches += 1
    return matches


def allocate(group_sizes, rng):
    # Greedy size balancing reserves entire visual groups for each split.
    total = sum(group_sizes.values())
    targets = dict(train=0.70 * total, val=0.15 * total, test=0.15 * total)
    buckets = Counter()
    order = list(group_sizes)
    rng.shuffle(order)
    order.sort(key=group_sizes.get, reverse=True)
    mapping = {}
    for group in order:
        split = min(targets, key=lambda s: (buckets[s]+0.5*group_sizes[group])/targets[s])
        mapping[group] = split
        buckets[split] += group_sizes[group]
    if set(mapping.values()) != set(targets):
        raise ValueError("Too few well-separated groups for a three-way split")
    return mapping


def save_csv(path, rows):
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    temporary.replace(path)


def build():
    cv.setNumThreads(1)
    cv.setRNGSeed(SEED)
    paths = sorted(p for p in (DATA / "images").glob("*/*") if p.is_file() and not p.name.startswith("."))
    if Counter(p.parent.name for p in paths) != Counter(EXPECTED):
        raise ValueError("Image inventory differs from pinned dataset")
    groups = Groups(len(paths))
    exact, fresh_first = {}, {}
    features, duplicate_of = [], {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for i, (digest, transforms) in enumerate(pool.map(inspect_photo, paths)):
            features.append(transforms)
            if digest in exact:
                groups.join(i, exact[digest])
                duplicate_of[i] = exact[digest]
            else:
                exact[digest] = i
            if paths[i].parent.name == "fresh":
                number = int(paths[i].stem.rsplit("_", 1)[1])
                end = next(boundary for boundary in FRESH_ENDS if number <= boundary)
                groups.join(i, fresh_first.setdefault(end, i))
    print("All photos decoded; checking rotated and mirrored copies", flush=True)
    match_count = merge_transforms(features, groups)
    members = defaultdict(list)
    for i in range(len(paths)):
        members[groups.find(i)].append(i)
    mixed = {g for g, ids in members.items() if len({paths[i].parent.name for i in ids}) > 1}
    by_class = defaultdict(dict)
    for g, ids in members.items():
        if g not in mixed:
            by_class[paths[g].parent.name][g] = sum(i not in duplicate_of for i in ids)
    rng = random.Random(SEED)
    assigned = {}
    for category in sorted(by_class):
        assigned.update(allocate(by_class[category], rng))
    included, excluded = [], []
    for i, p in enumerate(paths):
        group = groups.find(i)
        row = dict(path=p.relative_to(ROOT).as_posix(), label=int(p.parent.name != "fresh"),
                   subclass=p.parent.name, group=f"g{group:04d}")
        if group in mixed or i in duplicate_of:
            row["reason"] = "cross_subclass_group" if group in mixed else "identical_pixels"
            excluded.append(row)
        else:
            row["split"] = assigned[group]
            included.append(row)
    save_csv(DATA/"manifest.csv", included)
    if excluded:
        save_csv(DATA/"excluded.csv", excluded)
    else:
        (DATA/"excluded.csv").unlink(missing_ok=True)
    summary = dict(source_revision=REVISION, split_seed=SEED, source_images=len(paths),
                   identical_pixel_copies=len(duplicate_of), transform_merges=match_count,
                   mixed_groups=len(mixed), excluded_rows=len(excluded), retained_rows=len(included),
                   counts={k:dict(Counter(r["split"] for r in included if r["subclass"] == k)) for k in EXPECTED},
                   groups={k:len(by_class[k]) for k in EXPECTED},
                   split_groups={s:len({r["group"] for r in included if r["split"] == s}) for s in assigned.values()})
    (DATA/"audit.json").write_text(json.dumps(summary, indent=2)+"\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, help="Existing complete ZIP for the pinned commit")
    parser.add_argument("--use-local-images", action="store_true", help="Rebuild from the existing 5,000 downloaded images")
    args = parser.parse_args()
    if args.archive:
        unpack(args.archive)
    elif not args.use_local_images:
        with tempfile.TemporaryDirectory() as tmp:
            local = Path(tmp)/"source.zip"
            with urllib.request.urlopen(URL, timeout=120) as response, local.open("wb") as target:
                shutil.copyfileobj(response, target)
            unpack(local)
    build()
