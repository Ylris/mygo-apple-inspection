"""Rebuild the labelled Fruits-360 single-axis sample using upstream class metadata."""

import csv
import hashlib
import math
import re
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
IMAGE_REPO = "fruits-360-original-size"
META_REPO = "fruits-360-meta"
IMAGE_COMMIT = "d08d3d5b1abfdace697870b0f6aeee0a4edb74b4"
META_COMMIT = "33adb90fa9c738b90c468eac03f3639ffe9bea3a"
PREVIEWED = {"Apple Granny Smith 1", "Apple Red 1"}
MANIFEST_FIELDS = "fruit_id split media start_s end_s label truth_source source".split()


def url(repo, commit, path, tree=False):
    host = "https://github.com" if tree else "https://raw.githubusercontent.com"
    kind = "/tree" if tree else ""
    return f"{host}/fruits-360/{repo}{kind}/{commit}/{urllib.parse.quote(path)}"


def fetch(source):
    for attempt in range(4):
        try:
            with urllib.request.urlopen(source, timeout=30) as response:
                return response.read()
        except OSError:
            if attempt == 3:
                raise
            time.sleep(attempt + 1)


def direct_children(repo, commit, path):
    html = fetch(url(repo, commit, path, tree=True)).decode()
    return sorted({item.removeprefix(path + "/")
                   for item in re.findall(r'"path":"([^"]+)', html)
                   if item.startswith(path + "/") and item.count("/") == path.count("/") + 1})


def write_csv(name, fields, rows):
    with (HERE / name).open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def normalized(name):
    return name.lower().replace("_", " ").replace("delicios ", "delicious ")


def build_item(pair):
    image_class, meta_class = pair
    uid = "f360-" + normalized(meta_class).replace(" ", "-") + "-r0"
    truth = url(META_REPO, META_COMMIT, f"Meta/{meta_class}/info.txt")
    info = fetch(truth)
    label = int(re.search(rb"^DEFECTS\[2\]=([01])\s*$", info, re.M).group(1))
    (HERE / "meta" / (uid + ".txt")).write_bytes(info)
    folder = "Test/" + image_class
    candidates = sorted(int(match[1]) for child in direct_children(IMAGE_REPO, IMAGE_COMMIT, folder)
                        if (match := re.fullmatch(r"r0_(\d+)\.jpg", child)))
    if len(candidates) < 32:
        raise ValueError(f"Not enough published r0 frames for {image_class}")
    indices = [candidates[int(i)] for i in np.linspace(0, len(candidates) - 1, 32).round()]
    return dict(fruit_id=uid, meta_class=meta_class, image_class=image_class, split="", start_s=0,
                end_s=0, label=label, truth_source=truth, source=url(IMAGE_REPO, IMAGE_COMMIT, folder, tree=True),
                media=f"videos/{uid}.mp4", indices=indices)


def get_frame(spec):
    item, index = spec
    uid = item["fruit_id"]
    path = HERE / "frames" / uid / f"r0_{index}.jpg"
    frame_url = url(IMAGE_REPO, IMAGE_COMMIT, f"Test/{item['image_class']}/r0_{index}.jpg")
    if not path.is_file():
        path.parent.mkdir(exist_ok=True, parents=True)
        content = fetch(frame_url)
        if cv2.imdecode(np.frombuffer(content, np.uint8), cv2.IMREAD_COLOR) is None:
            raise ValueError(frame_url)
        path.write_bytes(content)
    return dict(fruit_id=uid, source_index=index, file=str(path.relative_to(HERE)),
                sha256=hashlib.sha256(path.read_bytes()).hexdigest(), source_url=frame_url)


def encode(item):
    uid = item["fruit_id"]
    images = [cv2.imread(str(HERE / "frames" / uid / f"r0_{k}.jpg")) for k in item["indices"]]
    if any(img is None for img in images):
        raise ValueError(uid)
    # Keep captured resolution and aspect ratio, pad varying crops to even dimensions.
    height, width = (2 * math.ceil(max(i.shape[d] for i in images) / 2) for d in [0, 1])
    writer = cv2.VideoWriter(str(HERE / item["media"]), cv2.VideoWriter_fourcc(*"avc1"),
                             6.0, (width, height))
    if not writer.isOpened():
        raise RuntimeError("H.264 encoder unavailable")
    try:
        for img in images:
            h, w = img.shape[:2]
            dy, dx = (height-h)//2, (width-w)//2
            canvas = np.full((height, width, 3), 255, dtype=np.uint8)
            canvas[dy:dy+h, dx:dx+w] = img
            writer.write(canvas)
    finally:
        writer.release()


def main():
    for sub in ["meta", "videos"]:
        (HERE / sub).mkdir(exist_ok=True)
    for name in ["dictionary.txt", "LICENSE"]:
        (HERE / "meta" / name).write_bytes(fetch(url(META_REPO, META_COMMIT, name)))
    image_classes = [n for n in direct_children(IMAGE_REPO, IMAGE_COMMIT, "Test")
                     if normalized(n).startswith("apple ")]
    meta_classes = {normalized(n): n for n in direct_children(META_REPO, META_COMMIT, "Meta")}
    pairs = [(n, meta_classes[normalized(n)]) for n in image_classes]
    with ThreadPoolExecutor(8) as pool:
        items = list(pool.map(build_item, pairs))
    for flag in [0, 1]:
        cohort = [i for i in items if i["label"] == flag and i["meta_class"] not in PREVIEWED]
        cohort.sort(key=lambda x: hashlib.sha256(("apple-v1|" + x["fruit_id"]).encode()).digest())
        for pos, item in enumerate(cohort):
            item["split"] = "val" if pos % 2 == 0 else "test"
    for item in items:
        if item["meta_class"] in PREVIEWED:
            item["split"] = "preview"
    items.sort(key=lambda x: x["fruit_id"])
    write_csv("objects.csv", ["meta_class","image_class",*MANIFEST_FIELDS], items)
    eligible = [i for i in items if i["split"] != "preview"]
    write_csv("验证清单.csv", MANIFEST_FIELDS, eligible)
    print("Locked split before inference",[(s,sum(i["split"]==s for i in items)) for s in ['val','test','preview']],flush=True)
    specs = [(item, index) for item in items for index in item["indices"]]
    with ThreadPoolExecutor(16) as pool:
        records = list(pool.map(get_frame, specs))
    write_csv("frames.csv", ["fruit_id","source_index","file","sha256","source_url"], records)
    for item in items:
        encode(item)
    print("Encoded",len(items),"real sequences and",len(records),"source frames.",flush=True)


if __name__ == "__main__":
    main()
