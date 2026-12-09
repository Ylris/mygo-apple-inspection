"""Build a candidate multi-view batch from the pinned FruitNet release."""
import argparse
import csv
import hashlib
import io
import json
import tempfile
import urllib.request
import zipfile
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageOps

HERE = Path(__file__).resolve().parent
URL = "https://zenodo.org/api/records/17609211/files/dataset.zip/content"
MD5 = "f79834dc04547f5f5e746d894cb06d17"
DOI = "10.5281/zenodo.17609211"
PAPER = "https://doi.org/10.1016/j.dib.2021.107686"
BATCH = "FruitNet-17609211-viewgroups-20261209-v1"
# Candidate windows were designated by viewing unscored chronological contact sheets.
# Dates/numbers, color, outline and persistent fruit-surface landmarks are reviewed per window.
WINDOWS = [
    ("Good","20190809_115459.jpg","20190809_115815.jpg","黄绿色偏扁，短梗，果肩褐色小斑聚集；8月9日上午，同一段拍摄换位置、换角度。"),
    ("Good","20190809_155831.jpg","20190809_160334.jpg","深红圆身、侧面黄绿色区域与细长暗色梗；同日下午，相比上午青果外观明显不同。"),
    ("Good","20190812_184730.jpg","20190812_185144.jpg","黄底带细密棕色点，短梗附近有锈色纹理；8月12日，黄度和细密斑点与前两组明显不同。"),
    ("Good","IMG20200728174107.jpg","IMG20200728174121.jpg","青背景、手托锥形红苹果，果皮具纵向细线及黄白条带；2020年7月的不同来源时段。"),
    ("Good","IMG_9467.JPG","IMG_9482.JPG","橙色背景，手掌中的翠绿色短果带明显绿色斑驳、小凸起和弯梗；iPhone SE于8月8日拍摄。"),
    ("Bad","IMG20200728175907.jpg","IMG20200728180010.jpg","褐红色心形果，果顶附近发黑，手套托果旋转后置于地面；2020年7月独立时段。"),
    ("Bad","IMG_20190824_175400_1.jpg","IMG_20190824_175437.jpg","黄褐色果体一侧明显塌陷，有白色弧形边界和不规则褐变，手部姿态随角度变化。"),
    ("Bad","IMG_20190910_171743.jpg","IMG_20190910_171804.jpg","红褐色钝圆苹果，萼端星形黑点周围有环状褐变和皱缩；与同日下一组条纹果区分。"),
    ("Bad","IMG_20190910_172306.jpg","IMG_20190910_172336.jpg","细长红黄条纹果，一侧有条形深色病斑和两处凹损，转动后可辨同一长条标志。"),
    ("Bad","IMG_8162.JPG","IMG_8182.JPG","淡黄果、表皮皱褶，萼部连着粗黑色裂纹；8月19日 iPhone 6 拍摄，与8月24日凹陷褐果不同。"),
]


def write_csv(name, rows):
    with (HERE/name).open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)


def build(source):
    with source.open("rb") as f:
        if hashlib.file_digest(f,"md5").hexdigest()!=MD5:
            raise ValueError("The source ZIP does not match Zenodo's published digest.")
    (HERE/"videos").mkdir(exist_ok=True)
    (HERE/"原始视图").mkdir(exist_ok=True)
    manifest=[]; evidence=[]; catalog=[]; previews=[]
    with zipfile.ZipFile(source) as z:
        for cls,first,last,note in WINDOWS:
            prefix=f"dataset/Apple_{cls}/"
            members=sorted(p for p in z.namelist() if p.startswith(prefix) and p.lower().endswith(".jpg"))
            lo=members.index(prefix+first);hi=members.index(prefix+last)
            if hi-lo+1<8: raise ValueError((first,last))
            indices=np.linspace(lo,hi,min(hi-lo+1,32)).round().astype(int)
            key=f"{DOI}:Apple_{cls}/{first}..{last}"
            uid="fn-"+hashlib.sha256(key.encode()).hexdigest()[:10]
            rawdir=HERE/"原始视图"/uid;rawdir.mkdir(exist_ok=True)
            pictures=[]
            for frame_no,j in enumerate(indices):
                member=members[j];raw=z.read(member);name=Path(member).name
                (rawdir/name).write_bytes(raw)
                with Image.open(io.BytesIO(raw)) as im:
                    pixels=ImageOps.exif_transpose(im).convert("RGB")
                    shot=im.getexif().get(306,"")
                    pictures.append(pixels)
                catalog.append(dict(fruit_id=uid,frame=frame_no,source_member=member,source_time=shot,
                                    source_sha256=hashlib.sha256(raw).hexdigest()))
            # Preserve aspect ratio. All frames from an object have a common capture size.
            W=max(x.width for x in pictures);H=max(x.height for x in pictures)
            W+=W%2;H+=H%2
            path=HERE/"videos"/(uid+".mp4")
            enc=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*"avc1"),6,(W,H))
            if not enc.isOpened():raise ValueError("H.264 encoder unavailable")
            try:
                for im in pictures:
                    canvas=Image.new("RGB",(W,H),(128,128,128));canvas.paste(im,((W-im.width)//2,(H-im.height)//2))
                    enc.write(cv2.cvtColor(np.asarray(canvas),cv2.COLOR_RGB2BGR))
            finally: enc.release()
            manifest.append(dict(fruit_id=uid,split="test",media="videos/"+path.name,start_s=0,end_s=0,label=int(cls=="Bad"),
                                 truth_source=f"{PAPER} | {DOI} {prefix}",source=f"https://doi.org/{DOI}",
                                 object_key=key,batch_id=BATCH))
            evidence.append(dict(fruit_id=uid,source_class=cls,first=first,last=last,
                                 source_window=hi-lo+1,selected_frames=len(pictures),object_review=note))
            previews.append((uid,cls,pictures))
    manifest.sort(key=lambda r:r["fruit_id"])
    write_csv("交接候选.csv",manifest);write_csv("对象复核.csv",evidence);write_csv("视图来源.csv",catalog)
    contact=Image.new("RGB",(128*8,166*len(previews)),"white")
    pen=ImageDraw.Draw(contact)
    for j,(uid,cls,pictures) in enumerate(previews):
        for i,idx in enumerate(np.linspace(0,len(pictures)-1,8).round().astype(int)):
            im=ImageOps.contain(pictures[idx],(124,128))
            contact.paste(im,(128*i,166*j))
            pen.text((128*i,166*j+129),f"{idx+1}/{len(pictures)}",fill="black")
        pen.text((2,166*j+145),f"{uid}  FruitNet {cls}",fill="black")
    contact.save(HERE/"逐组视角.jpg",quality=92)
    print(len(manifest),"groups,",len(catalog),"source photos")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--archive",type=Path)
    args=parser.parse_args()
    if args.archive:build(args.archive)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            filename=Path(tmp)/"fruitnet.zip";urllib.request.urlretrieve(URL,filename);build(filename)
