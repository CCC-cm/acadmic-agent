# -*- coding: utf-8 -*-
"""人脸识别服务：best*.pt 一人一权重，懒加载缓存；图片解码/校验/样张落盘都在这里；推理阻塞，调用方需放线程池；依赖缺失时优雅降级。"""

import base64
import binascii
import glob
import io
import os
import re
import secrets
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

from src import config

_face_cfg = config.face_config()
MODEL_DIR_REL = config.get("FACE_MODEL_DIR", "database")
MODEL_PATTERN = "best*.pt"
SAMPLE_DIR_REL = config.get("FACE_SAMPLE_DIR", "workspace/faces")

CONFIDENCE_THRESHOLD = _face_cfg["confidence"]
MAX_IMAGE_BYTES = _face_cfg["max_image_bytes"]
MAX_IMAGE_SIDE = _face_cfg["max_image_side"]
MAX_IMAGE_PIXELS = _face_cfg["max_image_pixels"]
SAMPLE_MAX_SIDE = _face_cfg["sample_max_side"]

_SAFE_NAME = re.compile(r"[^A-Za-z0-9_\-]+")


def _model_dir() -> str:
    return str(config.PROJECT_ROOT / MODEL_DIR_REL)


def _sample_dir() -> str:
    return str(config.PROJECT_ROOT / SAMPLE_DIR_REL)


# 权重文件名（best1.pt → best1）即模型键，供绑定表与前台识别结果使用
def _model_key(path: str) -> str:
    return os.path.splitext(os.path.basename(path))[0]


# best1、best2 ... best10 按数字自然排序，避免字符串排序打乱顺序
def _natural_key(text: str) -> List[Any]:
    return [int(part) if part.isdigit() else part.lower()
            for part in re.split(r"(\d+)", text)]


class FaceService:
    # 权重缓存：绝对路径 -> {key, model, labels, names, error}
    _models: Dict[str, Dict[str, Any]] = {}
    _models_lock = threading.Lock()
    _infer_lock = threading.Lock()

    @classmethod
    # 现有权重文件路径（只扫目录，不加载模型，启动与校验都很快）
    def model_paths(cls) -> List[str]:
        directory = _model_dir()
        if not os.path.isdir(directory):
            return []
        paths = glob.glob(os.path.join(directory, MODEL_PATTERN))
        return sorted(
            (path for path in paths if os.path.isfile(path)),
            key=lambda item: _natural_key(os.path.basename(item)),
        )

    @classmethod
    def model_keys(cls) -> List[str]:
        return [_model_key(path) for path in cls.model_paths()]

    @classmethod
    # 全部权重的可用信息：标签、是否就绪、是否可作身份模型
    def model_infos(cls) -> List[Dict[str, Any]]:
        return [cls._info_from_entry(cls._load_model(path)) for path in cls.model_paths()]

    @classmethod
    def model_info(cls, model_key: str) -> Optional[Dict[str, Any]]:
        model_key = (model_key or "").strip()
        if not model_key:
            return None
        for path in cls.model_paths():
            if _model_key(path) == model_key:
                return cls._info_from_entry(cls._load_model(path))
        return None

    @classmethod
    def _info_from_entry(cls, entry: Dict[str, Any]) -> Dict[str, Any]:
        labels = entry["labels"]
        ready = entry["model"] is not None
        # 单类别（或权重未就绪、无法判定类别）才允许绑定；多类别通用模型只展示不可用
        identity = len(labels) <= 1
        message = entry["error"]
        if ready and not identity:
            message = f"{len(labels)} 类通用检测模型，不能作为人脸身份模型"
        return {
            "key": entry["key"],
            "file": os.path.basename(entry["path"]),
            "labels": list(labels),
            "label": labels[0] if len(labels) == 1 else "",
            "ready": ready,
            "identity": identity,
            "bindable": identity,
            "login_ready": ready and identity,
            "message": message,
        }

    @classmethod
    # 模型就绪状态：失败时给出可读原因，前台与后台按需展示
    def status(cls) -> Dict[str, Any]:
        infos = cls.model_infos()
        if not infos:
            return {"ready": False, "message": "未找到人脸模型（database/best*.pt）", "models": []}
        usable = [info for info in infos if info["login_ready"]]
        if usable:
            return {"ready": True, "message": "", "models": infos}
        ready = next((info for info in infos if info["ready"]), None)
        if ready is None:
            message = next((info["message"] for info in infos if info["message"]), "人脸识别模型未就绪")
        else:
            message = "现有权重均非单类别身份模型，无法用于人脸登录"
        return {"ready": False, "message": message, "models": infos}

    @classmethod
    def _load_model(cls, path: str) -> Dict[str, Any]:
        cache_key = os.path.abspath(path)
        with cls._models_lock:
            entry = cls._models.get(cache_key)
            if entry is not None:
                return entry

            entry: Dict[str, Any] = {
                "key": _model_key(path),
                "path": path,
                "model": None,
                "labels": [],
                "names": {},
                "error": "",
            }
            try:
                from ultralytics import YOLO  # type: ignore

                model = YOLO(path)
                entry["model"] = model
                entry["names"] = getattr(model, "names", None) or {}
                entry["labels"] = cls._names_to_labels(entry["names"])
            except Exception:
                # 不把底层异常细节返回给前台，避免泄露部署信息
                entry["error"] = "人脸识别组件未安装或加载失败，请联系管理员安装 ultralytics 依赖"
            cls._models[cache_key] = entry
            return entry

    @classmethod
    def _names_to_labels(cls, names: Any) -> List[str]:
        if isinstance(names, dict):
            try:
                keys = sorted(names.keys(), key=lambda item: int(item))
            except (TypeError, ValueError):
                keys = sorted(names.keys())
            return [str(names[key]) for key in keys]
        if isinstance(names, (list, tuple)):
            return [str(item) for item in names]
        return []

    @classmethod
    # 解析 dataURL 或纯 base64，限制体积并校验文件头
    def decode_image(cls, raw_text: str) -> Tuple[Optional[bytes], str]:
        raw_text = (raw_text or "").strip()
        if not raw_text:
            return None, "请先拍摄或选择人脸照片"
        if raw_text.startswith("data:"):
            header, sep, payload = raw_text.partition(",")
            if not sep or ";base64" not in header.lower():
                return None, "图片格式不正确，仅支持 JPG / PNG / WebP"
            raw_text = payload
        try:
            data = base64.b64decode(raw_text, validate=True)
        except (binascii.Error, ValueError):
            return None, "图片数据不完整，请重新拍摄或选择"
        if not data:
            return None, "图片内容为空，请重新拍摄或选择"
        if len(data) > MAX_IMAGE_BYTES:
            return None, "图片过大，请选择 6MB 以内的照片"
        if data.startswith(b"\xff\xd8\xff"):
            return data, ""
        if data.startswith(b"\x89PNG\r\n\x1a\n"):
            return data, ""
        if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
            return data, ""
        return None, "图片格式不正确，仅支持 JPG / PNG / WebP"

    @classmethod
    # 用 Pillow 解码为 RGB 数组，同时限制尺寸避免解压炸弹
    def _load_pixels(cls, data: bytes):
        from PIL import Image
        import numpy as np

        Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
        try:
            image = Image.open(io.BytesIO(data))
            image.load()
        except Exception:
            raise ValueError("图片无法解析，请重新拍摄或选择")
        if image.width > MAX_IMAGE_SIDE or image.height > MAX_IMAGE_SIDE:
            raise ValueError("图片分辨率过高，请压缩后重试")
        return np.asarray(image.convert("RGB"))

    @classmethod
    # 单个权重推理：返回该权重的检测结果（同一权重通常只有一个身份类别）
    def _run_model(cls, entry: Dict[str, Any], pixels) -> List[Dict[str, Any]]:
        model = entry["model"]
        if model is None:
            return []
        results = model.predict(
            source=pixels[:, :, ::-1],
            conf=CONFIDENCE_THRESHOLD,
            imgsz=640,
            max_det=10,
            device="cpu",
            verbose=False,
        )
        names = entry["names"]
        detections: List[Dict[str, Any]] = []
        for result in results:
            boxes = getattr(result, "boxes", None)
            if boxes is None:
                continue
            classes = boxes.cls.tolist() if boxes.cls is not None else []
            confidences = boxes.conf.tolist() if boxes.conf is not None else []
            for class_id, confidence in zip(classes, confidences):
                class_id = int(class_id)
                if isinstance(names, dict):
                    label = str(names.get(class_id, class_id))
                elif isinstance(names, (list, tuple)) and 0 <= class_id < len(names):
                    label = str(names[class_id])
                else:
                    label = str(class_id)
                detections.append({
                    "face_label": label,
                    "confidence": round(float(confidence), 4),
                    "model_key": entry["key"],
                    "model_file": os.path.basename(entry["path"]),
                })
        return detections

    @classmethod
    # 执行检测：model_key 为空时推理全部单类别身份模型，否则只推理指定模型
    def predict(cls, data: bytes, model_key: Optional[str] = None):
        model_key = (model_key or "").strip()
        if model_key:
            path = cls._path_of(model_key)
            if path is None:
                return False, f"未找到人脸模型 {model_key}", []
            entry = cls._load_model(path)
            if entry["model"] is None:
                return False, entry["error"] or "人脸识别模型未就绪", []
            if len(entry["labels"]) > 1:
                return False, f"模型 {model_key} 为多类别通用模型，不能作为人脸身份模型", []
            entries = [entry]
        else:
            entries = [cls._load_model(path) for path in cls.model_paths()]
            entries = [entry for entry in entries if entry["model"] is not None and len(entry["labels"]) <= 1]
            if not entries:
                return False, cls.status()["message"] or "人脸识别模型未就绪", []

        try:
            pixels = cls._load_pixels(data)
        except ValueError as exc:
            return False, str(exc), []

        detections: List[Dict[str, Any]] = []
        try:
            with cls._infer_lock:
                for entry in entries:
                    detections.extend(cls._run_model(entry, pixels))
        except Exception:
            return False, "人脸识别失败，请稍后重试", []

        detections.sort(key=lambda item: item["confidence"], reverse=True)
        if not detections:
            return False, "未检测到人脸，请正对镜头并保证光线充足", []
        return True, "", detections

    @classmethod
    def _path_of(cls, model_key: str) -> Optional[str]:
        for path in cls.model_paths():
            if _model_key(path) == model_key:
                return path
        return None

    @classmethod
    # 登录识别：跨模型取最高分；任一模型检出多个目标即视为多人，避免合影误登录
    def recognize(cls, data: bytes):
        ok, message, detections = cls.predict(data)
        if not ok:
            return False, message, {}
        counts: Dict[str, int] = {}
        for item in detections:
            counts[item["model_key"]] = counts.get(item["model_key"], 0) + 1
        if any(count > 1 for count in counts.values()):
            return False, "检测到多张人脸，请确保画面中只有一人", {}
        top = dict(detections[0])
        top["candidates"] = detections
        return True, "", top

    @classmethod
    # 后台核验样张：只推理所选模型，必须恰好检出一个目标
    def verify_sample(cls, data: bytes, model_key: str):
        ok, message, detections = cls.predict(data, model_key)
        if not ok:
            return False, message, {}
        if len(detections) > 1:
            return False, "样张中检测到多张人脸，请上传单人清晰照片", {}
        return True, "", detections[0]

    @classmethod
    # 样张落盘：统一转 JPEG 并限制最长边，去除原图 EXIF 等隐私信息
    def save_sample(cls, username: str, model_key: str, data: bytes) -> str:
        from PIL import Image

        pixels = cls._load_pixels(data)
        image = Image.fromarray(pixels)
        if max(image.width, image.height) > SAMPLE_MAX_SIDE:
            image.thumbnail((SAMPLE_MAX_SIDE, SAMPLE_MAX_SIDE))

        sample_dir = _sample_dir()
        os.makedirs(sample_dir, exist_ok=True)
        safe_key = _SAFE_NAME.sub("_", model_key).strip("_") or "face"
        filename = (
            f"face_{secrets.token_hex(4)}_{safe_key}_"
            f"{time.strftime('%Y%m%d%H%M%S')}_{secrets.token_hex(3)}.jpg"
        )
        absolute = os.path.join(sample_dir, filename)
        image.save(absolute, format="JPEG", quality=90)
        return os.path.relpath(absolute, config.PROJECT_ROOT).replace("\\", "/")

    @classmethod
    # 样张绝对路径：只允许解析到样本目录内，阻断路径穿越
    def sample_abs_path(cls, relative_path: str) -> Optional[str]:
        relative_path = (relative_path or "").strip()
        if not relative_path:
            return None
        root = os.path.normpath(_sample_dir())
        absolute = os.path.normpath(os.path.join(str(config.PROJECT_ROOT), relative_path))
        if absolute == root or not absolute.startswith(root + os.sep):
            return None
        return absolute if os.path.isfile(absolute) else None

    @classmethod
    def remove_sample(cls, relative_path: str) -> bool:
        absolute = cls.sample_abs_path(relative_path)
        if not absolute:
            return False
        try:
            os.remove(absolute)
            return True
        except OSError:
            return False
