"""Screen source views for cross-folder repeats independently of classifier scores."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent


def read_frame(row):
    image = cv2.imread(str(HERE / row['file']))
    # Match total silhouettes for retrieval. Use local texture for confirmation.
    gray = cv2.cvtColor(cv2.resize(image, (192,192)), cv2.COLOR_BGR2GRAY)
    avg = cv2.resize(image, (24,24), interpolation=cv2.INTER_AREA).astype(np.float32)
    sift = cv2.SIFT_create(nfeatures=160)
    kp, desc = sift.detectAndCompute(gray, None)
    points = np.array([k.pt for k in kp], dtype=np.float32)
    return avg.flatten(), points, desc


def validate(a, b):
    p1, d1 = a
    p2, d2 = b
    if d1 is None or d2 is None or min(len(d1),len(d2)) < 8:
        return 0, 0
    pairs = [(m.queryIdx,m.trainIdx) for m,n in cv2.BFMatcher().knnMatch(d1,d2,k=2)
             if m.distance < 0.73 * n.distance]
    if len(pairs) < 8:
        return 0, 0
    ia, ib = zip(*pairs)
    src, dst = p1[list(ia)], p2[list(ib)]
    _, mask = cv2.estimateAffinePartial2D(src, dst, method=cv2.RANSAC, ransacReprojThreshold=2)
    if mask is None:
        return 0,0
    used = mask.ravel().astype(bool)
    area = min(cv2.contourArea(cv2.convexHull(arr[used])) for arr in [src,dst])
    return int(used.sum()), round(area,1)


def main():
    cv2.setNumThreads(1)
    with (HERE / "frames.csv").open() as f:
        frames = list(csv.DictReader(f))
    with (HERE / "objects.csv").open() as f:
        objects = list(csv.DictReader(f))
    # Four representative views per sequence, independent of defect score.
    contact = Image.new("RGB", (5*243,6*122), "white")
    draw = ImageDraw.Draw(contact)
    for i, item in enumerate(objects):
        uid = item["fruit_id"]
        local = [r for r in frames if r["fruit_id"] == uid]
        x,y = i%5*243,i//5*122
        for offset,idx in enumerate([0,8,16,24]):
            image = Image.open(HERE/local[idx]["file"]).convert("RGB")
            image.thumbnail((60,86))
            contact.paste(image,(x+offset*60,y))
        draw.text((x+3,y+85),f"{item['meta_class']} | {item['label']} | {item['split']}",fill="black")
    contact.save(HERE / "多角度样本.jpg", quality=90)
    ids = np.array([r['fruit_id'] for r in frames])
    with ThreadPoolExecutor(4) as ex:
        features = list(ex.map(read_frame,frames))
    thumbnails = np.stack([f[0] for f in features])
    seen, matches = set(), []
    for i in range(len(frames)):
        cost = ((thumbnails-thumbnails[i])**2).mean(axis=1)
        cost[ids==ids[i]] = np.inf
        for j in np.argsort(cost)[:12]:
            pair = tuple(sorted((i,int(j))))
            if pair in seen:
                continue
            seen.add(pair)
            count, area = validate(features[i][1:], features[j][1:])
            if count >= 8 and area >= 500:
                matches.append(dict(first=frames[i]['file'],second=frames[j]['file'],
                                    n_inliers=count,area=area,thumbnail_rmse=round(float(np.sqrt(cost[j])),2)))
    with (HERE/'同库跨目录几何候选.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=['first','second','n_inliers','area','thumbnail_rmse'])
        w.writeheader()
        w.writerows(sorted(matches,key=lambda r:-r['n_inliers']))
    repeated = sum(v-1 for v in Counter(row['sha256'] for row in frames).values())
    print(len(frames),"original images;",repeated,"exact repeats;",len(seen),"candidate pairs;",len(matches),"geometry flags.")


if __name__ == '__main__':
    main()
