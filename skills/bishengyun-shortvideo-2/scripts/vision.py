"""Optional CPU-only frame recognition. Only the explicit download command uses the network."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
import urllib.request

DEFAULT = Path(__file__).resolve().parent.parent / "models"
MODEL = "mobilenetv2-12.onnx"
LABELS = "synset.txt"
PREFIX = "/onnx/models/main/validated/vision/classification/"
FILES = {
    MODEL: ("https://media.githubusercontent.com/media" + PREFIX + "mobilenet/model/" + MODEL,
            "c0c3f76d93fa3fd6580652a45618618a220fced18babf65774ed169de0432ad5",
            16 * 1024 * 1024),
    LABELS: ("https://raw.githubusercontent.com" + PREFIX + LABELS,
             "acf75ef0abe89694b19056e0796401068b459c457baa30335f240c7692857355",
             64 * 1024),
}

# Use WordNet IDs so ambiguous fragments like "press", "box" or "monitor"
# cannot spuriously match unrelated classes.
GROUPS = {
    "打印": "n03924679 n04004767",
    "设计": "n03782006 n04152593 n03793489 n04069434 n03976467",
    "收款": "n02977058 n04548362",
    "沟通": "n02992529 n03187595 n03902125 n03759954",
    "装订": "n02840245 n07248320",
    "包装": "n02971356 n03127925 n03958227 n03291819",
    "招牌": "n06794110",
    "办公": "n03642806 n02870880 n03085013 n03179701 n03180011 n03337140 n03832673 n04505470",
    "交付": "n03709823 n03710193 n03796401 n04467665",
    "物料": "n03908618 n04116512 n03658185",
    "门店": "n02776631 n02791270 n02871525 n03089624 n03461385 n04200800 n04462240",
}
TAGS = {sid: tag for tag, codes in GROUPS.items() for sid in codes.split()}


def verified(raw, name):
    if hashlib.sha256(raw).hexdigest() != FILES[name][1]:
        raise RuntimeError(f"{name} 的 SHA-256 校验不符，请核对模型来源和版本")
    return raw


def read_file(folder, name):
    try:
        with (folder / name).open("rb") as handle:
            return verified(handle.read(FILES[name][2] + 1), name)
    except OSError as exc:
        raise RuntimeError(f"无法读取 {folder / name}，请先执行 vision.py download") from exc


def download(folder):
    folder.mkdir(exist_ok=True, parents=True)
    for name, (url, _, cap) in FILES.items():
        target = folder / name
        if target.exists():
            read_file(folder, name)
        else:
            # Never overwrite an existing file. Validate downloaded bytes before writing.
            with urllib.request.urlopen(url, timeout=45) as response:
                data = verified(response.read(cap + 1), name)
            with target.open("xb") as handle:
                handle.write(data)
            read_file(folder, name)
        print(f"已校验 {target}")


class Vision:
    def __init__(self, model_dir: Path | None = None):
        folder = Path(model_dir) if model_dir is not None else DEFAULT
        model = read_file(folder, MODEL)
        raw_labels = read_file(folder, LABELS)
        try:
            import numpy as np
            import onnxruntime as ort
            from PIL import Image, ImageOps
        except (ImportError, OSError) as exc:
            raise RuntimeError("此 Python 需要 numpy、Pillow、onnxruntime 才能离线识图") from exc
        self.np, self.Image, self.ops = np, Image, ImageOps
        self.labels = [line.split(" ", 1) for line in raw_labels.decode("utf-8").splitlines()]
        if len(self.labels) != 1000:
            raise RuntimeError("分类标签数量与模型不一致")
        try:
            opts = ort.SessionOptions()
            opts.intra_op_num_threads = 2
            opts.inter_op_num_threads = 1
            self.session = ort.InferenceSession(model, sess_options=opts, providers=["CPUExecutionProvider"])
            self.key = self.session.get_inputs()[0].name
        except Exception as exc:
            raise RuntimeError(f"初始化本地分类器失败：{exc}") from exc

    def _image(self, frame_path):
        try:
            with self.Image.open(frame_path) as frame:
                if frame.width * frame.height > 36000000:
                    raise ValueError("请先把大图缩为预览帧")
                return self.ops.exif_transpose(frame).convert("RGB")
        except (ValueError, OSError, self.Image.DecompressionBombError) as exc:
            raise RuntimeError(f"无法读取图片 {frame_path}，{exc}") from exc

    def fingerprint(self, frame_path) -> str:
        """64-bit difference hash for optional local near-duplicate checks."""
        thumb = self._image(frame_path).convert("L").resize((9, 8), self.Image.Resampling.LANCZOS)
        array = self.np.asarray(thumb)
        return self.np.packbits(array[:, 1:] > array[:, :-1]).tobytes().hex()

    def classify(self, frame_path) -> list[dict]:
        # MobileNetV2 ImageNet normalization, center crop at 224 of the 256 short side.
        np = self.np
        img = self.ops.fit(self._image(frame_path), (256, 256), method=self.Image.Resampling.BILINEAR)
        x = np.asarray(img.crop((16, 16, 240, 240)), dtype=np.float32) / 255.0
        x = (x - np.array([.485, .456, .406], np.float32)) / np.array([.229, .224, .225], np.float32)
        tensor = np.ascontiguousarray(x.transpose(2, 0, 1)[None], dtype=np.float32)
        try:
            scores = self.session.run(None, {self.key: tensor})[0].reshape(-1)
        except Exception as exc:
            raise RuntimeError(f"本地模型推理失败：{exc}") from exc
        if scores.size != len(self.labels) or not np.all(np.isfinite(scores)):
            raise RuntimeError("本地分类结果异常")
        probabilities = np.exp(scores - scores.max())
        probabilities /= probabilities.sum()
        result = []
        for idx in np.argsort(-probabilities)[:5]:
            code, label = self.labels[int(idx)]
            result.append({"label": label.split(",")[0], "score": round(float(probabilities[idx]), 6),
                           "tag": TAGS.get(code, "")})
        return result


def main():
    parser = argparse.ArgumentParser(description="毕昇云离线画面标签")
    commands = parser.add_subparsers(dest="action", required=True)
    for command in ("download", "classify"):
        sub = commands.add_parser(command)
        sub.add_argument("--dir", type=Path, default=DEFAULT, help="本地模型目录")
        if command == "classify":
            sub.add_argument("frame", type=Path)
    args = parser.parse_args()
    if args.action == "download":
        download(args.dir)
    else:
        print(json.dumps(Vision(args.dir).classify(args.frame), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    try:
        main()
    except (OSError, RuntimeError) as exc:
        sys.exit(f"离线分类未完成：{exc}")
