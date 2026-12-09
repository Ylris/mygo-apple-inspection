"""The image encoder and image-level classifier used by training and the demo."""
from pathlib import Path
import hashlib
import json

import numpy as np
from PIL import Image, ImageOps
from scipy.special import expit
import torch
from torchvision import models, transforms

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / "artifacts"
WEIGHTS = ARTIFACTS / "resnet18-f37072fd.pth"
WEIGHTS_URL = "https://download.pytorch.org/models/resnet18-f37072fd.pth"
WEIGHTS_SHA256 = "f37072fd47e89c5e827621c5baffa7500819f7896bbacec160b1a16c560e07ec"
HEAD = ARTIFACTS / "classifier.json"
IMAGE_SIZE = (224, 224)
NORMALIZE = transforms.Compose([
    transforms.ToTensor(),
    transforms.Normalize((0.485, 0.456, 0.406), (0.229, 0.224, 0.225)),
])


def preprocess(image):
    """Retain the full fruit, including defects near its outline."""
    rgb = ImageOps.exif_transpose(image).convert("RGB")
    padded = ImageOps.pad(rgb, IMAGE_SIZE, method=Image.Resampling.BILINEAR,
                          color=(124, 116, 104))
    return NORMALIZE(padded)


class Encoder:
    def __init__(self):
        with WEIGHTS.open("rb") as weights_file:
            if hashlib.file_digest(weights_file, "sha256").hexdigest() != WEIGHTS_SHA256:
                raise ValueError("ResNet-18 权重校验失败，请重新下载权重。")
        self.device = "mps" if torch.backends.mps.is_available() else "cpu"
        self.network = models.resnet18(weights=None)
        self.network.load_state_dict(torch.load(WEIGHTS, map_location="cpu", weights_only=True))
        self.network.fc = torch.nn.Identity()
        self.network.eval().requires_grad_(False).to(self.device)

    @torch.inference_mode()
    def encode(self, images):
        if not images:
            return np.empty((0, 512), dtype=np.float32)
        batch = torch.stack([preprocess(image) for image in images]).to(self.device)
        return self.network(batch).cpu().numpy()


class Predictor:
    def __init__(self, head):
        self.encoder = Encoder()
        self.coef = np.asarray(head["coef"])
        self.intercept = float(head["intercept"])
        self.mean = np.asarray(head["mean"])
        self.scale = np.asarray(head["scale"])
        self.threshold = float(head["threshold"])

    def predict_images(self, images: list[Image.Image]) -> list[float]:
        features = self.encoder.encode(images)
        standardized = (features - self.mean) / self.scale
        return expit(standardized @ self.coef + self.intercept).tolist()


def load_predictor() -> Predictor:
    if not HEAD.is_file():
        raise FileNotFoundError("缺少训练好的分类器 artifacts/classifier.json，请先运行 train.py。")
    return Predictor(json.loads(HEAD.read_text(encoding="utf-8")))
