"""Screen fruit-video sample frames against the exact stage-02 training inventory."""
import argparse
import csv
from functools import lru_cache
from pathlib import Path

import cv2 as cv
import numpy as np

from evaluate_fruits import ROOT, load_manifest, write_csv

SIZE = 112


def crop_normalized(image):
    # Remove the white margins often added to Fruits-360 releases. Retain fruit outline.
    h, w = image.shape[:2]
    background = np.min(image, axis=2) > 215
    edge = np.concatenate([background[0], background[-1], background[:,0], background[:,-1]])
    if edge.mean() > 0.45:
        mask = np.uint8(~background)
        n, _, objects, _ = cv.connectedComponentsWithStats(mask)
        if n > 1:
            x,y,bw,bh,area = objects[1+np.argmax(objects[1:,cv.CC_STAT_AREA])]
            if area > .015*h*w:
                image = image[y:y+bh, x:x+bw]
    return cv.resize(image,(SIZE,SIZE),interpolation=cv.INTER_AREA)


def thumbnail(image):
    return cv.resize(image,(24,24),interpolation=cv.INTER_AREA).flatten().astype(np.float32)


@lru_cache(maxsize=4096)
def training_canvas(path):
    image = cv.imread(str(ROOT/path))
    if image is None: raise ValueError(f"缺少训练图像 {path}")
    return crop_normalized(image)


def pairs(video):
    cap = cv.VideoCapture(str(video))
    try:
        length = int(cap.get(cv.CAP_PROP_FRAME_COUNT))
        if length < 8: raise ValueError(f"视频缺少足够画面 {video}")
        for t in np.unique(np.linspace(0,length-1,min(length,16),dtype=int)):
            cap.set(cv.CAP_PROP_POS_FRAMES,int(t))
            ok, pixels = cap.read()
            if not ok: raise ValueError(f"视频解码失败 {video} 帧 {t}")
            yield int(t), crop_normalized(pixels)
    finally:
        cap.release()


def foreground_error(q, a):
    foreground = (q.min(axis=2)<215) | (a.min(axis=2)<215)
    if foreground.sum()<.01*SIZE*SIZE: return float("inf")
    return float(np.abs(q.astype(np.int16)-a.astype(np.int16))[foreground].mean())


def audit(rows, paths, output):
    train_matrix = np.stack([thumbnail(training_canvas(p)) for p in paths])
    norms = np.einsum("ij,ij->i", train_matrix, train_matrix)
    records = []
    for row in rows:
        views = []
        orientations = []
        for t,frame in pairs(row["location"]):
            for k in range(4):
                canonical = np.rot90(frame,k)
                for flip in (False,True):
                    view = np.ascontiguousarray(canonical[:,::-1] if flip else canonical)
                    views.append(view)
                    orientations.append((t,k,flip))
        query_matrix = np.stack([thumbnail(v) for v in views])
        d2 = norms[None,:] + np.einsum("ij,ij->i",query_matrix,query_matrix)[:,None] - 2.0*query_matrix@train_matrix.T
        candidates = np.argpartition(d2, 4, axis=1)[:,:5]
        best = (float("inf"), 0, 0)
        for i,idxs in enumerate(candidates):
            for j in idxs:
                best = min(best, (foreground_error(views[i],training_canvas(paths[j])),i,int(j)))
        score,i,j=best
        frame,k,flip=orientations[i]
        records.append(dict(fruit_id=row["fruit_id"], split=row["split"], label=row["label"],
                            nearest_train_path=paths[j], sample_frame=frame, quarter_turns=k,
                            mirror=int(flip), closest_foreground_pixel_mae=round(score,3),
                            review_or_exclude=int(score<=12)))
    write_csv(output, records)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest",type=Path)
    parser.add_argument("out",type=Path)
    args=parser.parse_args()
    rows=load_manifest(args.manifest.resolve())
    with (ROOT/"data/manifest.csv").open() as f:
        train_paths=[r["path"] for r in csv.DictReader(f) if r["split"]=="train"]
    audit(rows,train_paths,args.out)
