# -*- coding: utf-8 -*-
"""人脸绑定仓储与服务降级测试。

说明：本工程权重目录初始无 best*.pt，也未安装 ultralytics 时，
服务应优雅降级（status 未就绪、recognize 拒绝），不抛底层异常。
"""

import io
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from PIL import Image

from src.models.face import FaceRepository
from src.service import auth_service
from src.service.face import FaceService


def _jpeg_bytes() -> bytes:
    image = Image.new("RGB", (64, 64), (200, 200, 200))
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG")
    return buffer.getvalue()


def test_decode_image_empty_and_bad():
    _, error = FaceService.decode_image("")
    assert error
    _, error = FaceService.decode_image("data:image/png;base64,@@@not-base64@@@")
    assert error


def test_decode_image_valid_jpeg():
    import base64

    raw = _jpeg_bytes()
    data, error = FaceService.decode_image(base64.b64encode(raw).decode())
    assert error == ""
    assert data == raw


def test_status_degrades_without_weights():
    status = FaceService.status()
    assert "ready" in status
    assert isinstance(status["models"], list)


def test_face_bind_unbind_roundtrip():
    username = "face_tmp_user"
    try:
        auth_service.create_account(username, "pwd123", "人脸测试", role="student")
        ok, msg, old_sample = FaceRepository.bind(username, "best_tmp", "face_cm", None)
        assert ok, msg

        binding = FaceRepository.get_binding_by_user(username)
        assert binding is not None
        assert binding["model_key"] == "best_tmp"

        # 同一模型再绑到他人应被占用拦截
        auth_service.create_account("face_tmp_other", "pwd123", "另一人", role="student")
        ok, msg, _ = FaceRepository.bind("face_tmp_other", "best_tmp", "face_cm", None)
        assert not ok
        assert "已绑定" in msg

        ok, msg, sample = FaceRepository.unbind(username)
        assert ok
        assert FaceRepository.get_binding_by_user(username) is None
    finally:
        FaceRepository.delete_by_users([username, "face_tmp_other"])
        auth_service.delete_account(username)
        auth_service.delete_account("face_tmp_other")


if __name__ == "__main__":
    test_decode_image_empty_and_bad()
    test_decode_image_valid_jpeg()
    test_status_degrades_without_weights()
    test_face_bind_unbind_roundtrip()
    print("test_face 全部通过")
