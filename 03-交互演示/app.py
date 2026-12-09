"""Run the apple inspection demo locally with .venv/bin/python app.py."""

import argparse
import csv
import json
from functools import lru_cache
import os
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

os.environ["GRADIO_ANALYTICS_ENABLED"] = "False"
os.environ.setdefault("HF_HUB_OFFLINE", "1")

import gradio as gr
import numpy as np
from PIL import ImageOps
from matplotlib.figure import Figure
from scipy.special import expit
from sklearn.metrics import roc_auc_score, roc_curve
from starlette.routing import Mount
from starlette.staticfiles import StaticFiles
from screening import counts, judgement, video_frames

ROOT = Path(__file__).resolve().parents[1]
# The image classifier lives in the model stage, also when this entry point is launched directly.
sys.path.insert(0, str(ROOT / "02-图像模型与评估"))
PHOTO_SET = "公开测试照片"
VALIDATION_SET = "公开验证照片"
ROT_SET = "腐烂判定 · 留出测试照片"
ROT_MODEL = ROOT / "08-mygo应用与汇报/model"
WAIT_PHOTO = "选择一张苹果照片，再点击「判定苹果外观」。"
WAIT_VIDEO = "上传或选择单果视频，再点击「判定滚动苹果」。"
FRUIT_SET = "本场实物苹果"
UPLOAD = "上传实物视频"
EXAMPLE_VIDEOS = {
    "Fruits-360 · Granny Smith": ROOT / "examples/apple_granny_smith_1.mp4",
    "Fruits-360 · Apple Red": ROOT / "examples/apple_red_1.mp4",
}


PUBLIC_LABELS = {name: 0 for name in EXAMPLE_VIDEOS}
FRUIT_STAGE = ROOT / "04-整果验证"
fruit_predictions = FRUIT_STAGE / "results/test_per_fruit.csv"
if fruit_predictions.is_file():
    with fruit_predictions.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            source_name = "转台留出 · " + row["fruit_id"].removeprefix("f360-").removesuffix("-r0")
            path = FRUIT_STAGE / "公开资料" / "videos" / Path(row["media"]).name
            if path.is_file():
                EXAMPLE_VIDEOS[source_name] = path
                PUBLIC_LABELS[source_name] = int(row["label"])


@lru_cache(maxsize=1)
def predictor():
    from model import load_predictor
    return load_predictor()


@lru_cache(maxsize=1)
def rot_head():
    return json.loads((ROT_MODEL / "rot_classifier.json").read_text(encoding="utf-8"))


def both_scores(images):
    defect = predictor()
    features = defect.encoder.encode(images)
    rot = rot_head()
    return (
        expit(((features - defect.mean) / defect.scale) @ defect.coef + defect.intercept),
        expit(((features - rot["mean"]) / rot["scale"]) @ rot["coef"] + rot["intercept"]),
    )


def appearance(rot_score, defect_score, defect_threshold):
    if rot_score >= rot_head()["threshold"]:
        return "疑似烂果", "可见果面有腐烂迹象，建议取出复检。"
    if defect_score >= defect_threshold:
        return "未见明显腐烂", "外观有其他缺陷迹象，建议人工查看碰伤或疮痂。"
    return "未见明显腐烂", "本次拍到的果面外观正常。"


def read_photos(split):
    with (ROOT / f"artifacts/{split}_predictions.csv").open(encoding="utf-8-sig") as stream:
        return [dict(path=row["path"], label=int(row["label"]), score=float(row["score"]))
                for row in csv.DictReader(stream)]


def photo_result(photo, threshold):
    if photo is None:
        raise gr.Error("请上传或选择一张苹果照片。")
    image = ImageOps.exif_transpose(photo).convert("RGB")
    defects, rots = both_scores([image])
    label, note = appearance(rots[0], defects[0], threshold)
    return (f"### {label}\n\n{note}\n\n"
            f"腐烂风险 **{100 * rots[0]:.2f} / 100**　·　一般外观缺陷 **{100 * defects[0]:.2f} / 100**")


def video_result(path, start, end, threshold, source=UPLOAD):
    try:
        frames = video_frames(path, 0.0 if start is None else start, 0.0 if end is None else end)
    except ValueError as error:
        raise gr.Error(str(error)) from error
    defects, rots = both_scores([frame.image for frame in frames])
    defect_index, rot_index = int(np.argmax(defects)), int(np.argmax(rots))
    score, rot_score = float(defects[defect_index]), float(rots[rot_index])
    label, note = appearance(rot_score, score, threshold)
    frame = frames[rot_index]
    summary = (f"### {label}\n\n{note}\n\n"
               f"{len(frames)} 个视角中腐烂风险最高为 {100*rot_score:.2f}/100（{frame.seconds:.2f} 秒），"
               f"一般外观缺陷最高为 {100*score:.2f}/100（{frames[defect_index].seconds:.2f} 秒）。"
               "腐烂提示沿用照片判据，尚待逐果腐烂标注验证。")
    if source in PUBLIC_LABELS:
        reference = "明显缺陷" if PUBLIC_LABELS[source] else "几乎无缺陷"
        summary += f"　·　作者标注的对象外观：{reference}"
    summary += "\n\n| 视频时间 | 腐烂风险分 | 一般外观缺陷分 |\n|---:|---:|---:|\n"
    summary += "\n".join(f"| {view.seconds:.2f} 秒 | {100*rot:.2f} | {100*defect:.2f} |"
                         for view, rot, defect in zip(frames, rots, defects))
    return frame.image, summary, {"score": score, "seconds": frames[defect_index].seconds,
                                  "threshold": threshold, "source": source, "rot_score": rot_score,
                                  "rot_label": label}


def count_summary(rows, threshold, unit, target="缺陷"):
    if not rows:
        return "尚无实物记录。请先在「滚动视频」中检测一颗苹果并登记人工标签。"
    tp, fn, fp, tn = counts(rows, threshold)
    return (f"共 **{len(rows)} {unit}**，阈值 **{threshold:.4f}**\n\n"
            f"| 检出{target} | 漏检{target} | 误判为{target} | 正确判为阴性 |\n"
            f"|---:|---:|---:|---:|\n| {tp} | {fn} | {fp} | {tn} |")


def threshold_plot(rows, threshold):
    if {r["label"] for r in rows} != {0, 1}:
        return None
    fpr, tpr, _ = roc_curve([r["label"] for r in rows], [r["score"] for r in rows])
    tp, fn, fp, tn = counts(rows, threshold)
    figure = Figure(figsize=(4.2, 3), layout="constrained")
    axis = figure.subplots()
    axis.plot([0, 1], [0, 1], color="#aaa", linestyle="--", linewidth=1)
    axis.plot(fpr, tpr, color="#6941A5", linewidth=2)
    axis.set_title(f"ROC AUC = {roc_auc_score([r['label'] for r in rows], [r['score'] for r in rows]):.3f}")
    axis.scatter([fp / (fp + tn)], [tp / (tp + fn)], s=55, c="#b04422", zorder=3)
    axis.set(xlabel="False positive rate", ylabel="True positive rate",
             xlim=(-.025, 1.025), ylim=(-.025, 1.025))
    return figure


def add_fruit(fruit_id, label, result, records):
    fruit_id = (fruit_id or "").strip()
    if not result or not fruit_id or label is None:
        raise gr.Error("请先分析视频，并填写实物编号和人工标签。")
    if result["source"] != UPLOAD:
        raise gr.Error("此入口用于登记本场实物。请上传已人工检查的实物视频。")
    row = dict(fruit_id=fruit_id, label=int(label == "有可见缺陷"),
               score=result["score"], seconds=result["seconds"], threshold=result["threshold"],
               rot_score=result["rot_score"], rot_label=result["rot_label"])
    updated = [r for r in (records or []) if r["fruit_id"] != fruit_id] + [row]
    return updated, f"已登记 **{len(updated)} 颗**苹果。同一编号保留最近一次结果。"


def export_fruit(records):
    if not records:
        raise gr.Error("当前没有可导出的实物记录。")
    with NamedTemporaryFile(mode="w", suffix=".csv", prefix="apple-batch-", delete=False,
                            encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["fruit_id","label","score","seconds","threshold","decision",
                                                    "rot_score","rot_label"])
        writer.writeheader()
        for row in records:
            writer.writerow(dict(row, decision=judgement(row["score"], row["threshold"])))
    return stream.name


def build_app():
    threshold = float(predictor().threshold)
    fruit_metrics_path = ROOT / "04-整果验证" / "results" / "test_metrics.json"
    fruit_metrics = json.loads(fruit_metrics_path.read_text()) if fruit_metrics_path.is_file() else None
    video_threshold = fruit_metrics["threshold"] if fruit_metrics else threshold
    photos = read_photos("test")
    image_batches = {VALIDATION_SET: read_photos("val"), PHOTO_SET: photos}
    with (ROT_MODEL / "rot_test_predictions.csv").open(encoding="utf-8-sig", newline="") as stream:
        image_batches[ROT_SET] = [dict(label=int(row["label"]), score=float(row["score"]))
                                  for row in csv.DictReader(stream)]

    def summary(dataset, value, fruits):
        return (count_summary(image_batches[dataset], value, "张照片", "腐烂" if dataset == ROT_SET else "缺陷") if dataset in image_batches
                else count_summary(fruits or [], value, "颗苹果"))

    def plot(dataset, value, fruits):
        return threshold_plot(image_batches[dataset] if dataset in image_batches else (fruits or []), value)

    def select_video(name):
        path = EXAMPLE_VIDEOS.get(name)
        return gr.Video(value=str(path) if path else None, interactive=path is None)

    with gr.Blocks(title="mygo · 苹果外观判定") as demo:
        gr.Markdown("# mygo · 课堂评分实验室")
        gr.Markdown("[打开采购品质推断与报告可视化](/mygo/)　·　先估甜度和脆度，再判品质。下方实验室保留外观缺陷检查与逐果登记。")
        fruits = gr.State([])
        latest = gr.State(None)

        with gr.Tab("照片筛查"):
            with gr.Row():
                photo = gr.Image(type="pil", label="拍照或上传一张苹果照片", height=340, sources=["upload", "webcam"])
                with gr.Column():
                    check_photo = gr.Button("判定苹果外观", variant="primary")
                    photo_note = gr.Markdown(WAIT_PHOTO, label="外观判定", show_label=True,
                                             elem_classes=["apple-result"])
                    with gr.Accordion("外观缺陷实验设置", open=False):
                        photo_threshold = gr.Number(value=threshold, minimum=0, maximum=1, label="外观缺陷阈值")
            example_paths = []
            with (ROT_MODEL / "rot_test_predictions.csv").open(encoding="utf-8-sig", newline="") as stream:
                samples = list(csv.DictReader(stream))
            for subclass in ("fresh", "rot_defect", "bruise_defect"):
                example = next((ROOT / row["path"] for row in samples if row["subclass"] == subclass), None)
                if example and example.is_file():
                    example_paths.append([str(example)])
            if example_paths:
                gr.Examples(examples=example_paths, inputs=photo, label="公开留出照片")
            check_photo.click(photo_result, [photo, photo_threshold], photo_note, api_name="inspect_photo")
            photo.change(lambda: WAIT_PHOTO, outputs=photo_note, queue=False)
            photo_threshold.change(lambda: WAIT_PHOTO, outputs=photo_note, queue=False)

        with gr.Tab("滚动视频"):
            gr.Markdown("每段视频只拍一颗滚动的苹果。请选定果面清晰可见的时段，程序分 8 段取帧，以最高缺陷分数决定是否复检。")
            with gr.Row():
                with gr.Column():
                    video_options = [name for name, path in EXAMPLE_VIDEOS.items() if path.is_file()]
                    source = gr.Dropdown([UPLOAD, *video_options], value=UPLOAD, label="视频来源")
                    if video_options:
                        gr.Markdown("Fruits-360 的每段短片来自一个对象的实拍旋转序列。分析完成后可对照作者的外观标注。")
                    video = gr.Video(label="单果视频", sources=["upload"], height=260)
                    check_video = gr.Button("判定滚动苹果", variant="primary")
                    with gr.Accordion("选取视频时段与实验设置", open=False):
                        with gr.Row():
                            start = gr.Number(value=0, minimum=0, label="开始秒数")
                            end = gr.Number(value=0, minimum=0, label="结束秒数（0 为片尾）")
                        vt = gr.Number(value=video_threshold, minimum=0, maximum=1, label="整果外观缺陷阈值")
                with gr.Column():
                    video_note = gr.Markdown(WAIT_VIDEO, label="外观判定", show_label=True,
                                             elem_classes=["apple-result"])
                    best = gr.Image(type="pil", label="最疑似腐烂的视角", interactive=False, height=260)
            with gr.Accordion("登记实物与人工标签", open=False):
                fruit_id = gr.Textbox(label="果实编号，如 A01")
                label = gr.Radio(["外观正常", "有可见缺陷"], label="人工检查结果")
                record = gr.Button("加入本场实物记录")
                record_note = gr.Markdown()
                with gr.Row():
                    export = gr.Button("导出实物记录")
                    file_out = gr.File(label="实物逐果结果 CSV", interactive=False)
            source.change(select_video, source, video, queue=False)
            check_video.click(video_result, [video, start, end, vt, source], [best, video_note, latest],
                              api_name="inspect_video")
            for field in (source, video, start, end, vt):
                field.change(lambda: (None, WAIT_VIDEO, None), outputs=[best, video_note, latest], queue=False)
            record.click(add_fruit, [fruit_id, label, latest, fruits], [fruits, record_note])
            export.click(export_fruit, fruits, file_out)

        if fruit_metrics:
            with gr.Tab("整果验证"):
                m = fruit_metrics
                gr.Markdown(
                    f"### 转台留出测试 · {m['fruits']} 个对象序列\n"
                    f"整果阈值 **{video_threshold:.3f}** 在另外的验证序列上选定。"
                    "每个对象取一个旋转序列，参考标签采用作者记录的对象类别外观属性。\n\n"
                    "| 参考外观 | 送复检 | 放行 |\n|---|---:|---:|\n"
                    f"| 明显缺陷 | {m['tp']} | {m['fn']} |\n"
                    f"| 几乎无缺陷 | {m['fp']} | {m['tn']} |\n\n"
                    "这些结果适用于本批公开转台画面。采购分选线上的灯光、背景和运动方式需现场验证。"
                )

                batch_path = ROOT / "07-整果误拦分析/FruitNet配对结果/比较结果.json"
                if batch_path.is_file():
                    audit = json.loads(batch_path.read_text(encoding="utf-8"))
                    gr.Markdown("### FruitNet 外部批次 · 同一组画面的两种判定规则")
                    rows = []
                    for key, name in [("baseline", "最高分"), ("candidate", "第二高分")]:
                        rule = audit[key]
                        rows.append([name, rule["threshold"],
                                     f"{rule['tp']} / {audit['defective_n']}",
                                     f"{rule['fp']} / {audit['normal_n']}"])
                    gr.Dataframe(value=rows, headers=["判定规则", "固定门槛", "检出 Bad", "误拦 Good"],
                                 datatype=["str", "number", "str", "str"], interactive=False)
                    gr.Markdown("参考标签来自发布者的 Good / Bad 分级。每组由拍摄顺序和果面特征对应的实拍照片组成。"
                                f" 改变判定的对象有 {len(audit['changed_objects'])} 个。")

        with gr.Tab("ROC 与 AUC"):
            dataset = gr.Radio([ROT_SET, VALIDATION_SET, PHOTO_SET, FRUIT_SET], value=ROT_SET, label="评估样本（其余三组评估外观缺陷）")
            slider = gr.Slider(0, 1, value=rot_head()["threshold"], step=0.0001, label="实验判定阈值（达到阈值即判为阳性）")
            dataset.change(lambda name: rot_head()["threshold"] if name == ROT_SET else
                           (video_threshold if name == FRUIT_SET else threshold), dataset, slider, queue=False)
            stat = gr.Markdown(summary(ROT_SET, rot_head()["threshold"], []))
            curve = gr.Plot(plot(ROT_SET, rot_head()["threshold"], []),
                            label="ROC 曲线 · 红点对应当前阈值")
            for control in (dataset, slider, fruits):
                control.change(summary, [dataset, slider, fruits], stat, queue=False)
                control.change(plot, [dataset, slider, fruits], curve, trigger_mode="always_last")
    return demo


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="在本机启动苹果外观分选演示")
    parser.add_argument("--open", action="store_true", help="启动后打开浏览器")
    parser.add_argument("--port", type=int, default=None, help="本地端口，默认自动选择")
    args = parser.parse_args()
    os.chdir(ROOT)
    purple = gr.themes.Color("#F7F5FB", "#EAE2F5", "#DBCDF0", "#C5ACDD", "#A18AC7",
                             "#845FB9", "#6941A5", "#573789", "#45296B", "#352046", "#301A52")
    theme = gr.themes.Soft(primary_hue=purple, neutral_hue="slate",
                           font=["Microsoft YaHei", "PingFang SC", "system-ui", "sans-serif"])
    css = """
    .gradio-container { max-width: 1120px !important; margin: auto; }
    .apple-result { padding: 1.35rem !important; border: 1px solid var(--border-color-primary);
                    border-radius: 12px; background: var(--block-background-fill); }
    .apple-result p { line-height: 1.7; }
    .apple-result h3 { font-size: 1.7rem; margin: .3rem 0 .7rem; }
    """
    web = StaticFiles(directory=ROOT / "08-mygo应用与汇报/web", html=True)
    build_app().launch(server_name="127.0.0.1", server_port=args.port, share=False, css=css,
                       app_kwargs={"routes": [Mount("/mygo", app=web)]},
                       inbrowser=args.open, theme=theme,
                       footer_links=[])
