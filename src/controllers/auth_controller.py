# -*- coding: utf-8 -*-
"""鉴权控制器：登录 / 人脸登录 / 退出 / 身份 / 账号管理 / 人脸绑定。"""

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import FileResponse

from src.models.dto import (
    AccountCreateRequest,
    AccountToggleRequest,
    FaceBindRequest,
    FaceLoginRequest,
    LoginRequest,
)
from src.models.face import FaceRepository
from src.service import auth_service
from src.service.auth_deps import get_admin, get_current_user
from src.service.face import FaceService

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login")
def sign_in(req: LoginRequest) -> Dict[str, Any]:
    result = auth_service.login(req.username.strip(), req.password)
    if result is None:
        raise HTTPException(status_code=401, detail="账号或密码错误，或账号已停用。")
    return result


@router.post("/face-login")
def face_login(req: FaceLoginRequest) -> Dict[str, Any]:
    """人脸登录：识别身份模型 → 匹配已绑定账号 → 校验启用状态 → 签发令牌。"""
    data, error = FaceService.decode_image(req.image)
    if error:
        raise HTTPException(status_code=400, detail=error)

    try:
        ok, message, result = FaceService.recognize(data)
    except Exception:
        ok, message, result = False, "人脸识别服务异常，请稍后重试", {}
    if not ok:
        raise HTTPException(status_code=401, detail=message)

    # 已登记模型优先：按置信度从高到低，匹配第一个已绑定账号的模型
    binding = None
    for candidate in result.get("candidates") or [result]:
        binding = FaceRepository.get_binding_for_detection(
            candidate.get("model_key", ""), candidate.get("face_label", "")
        )
        if binding:
            break
    if not binding:
        face_name = result.get("face_label") or result.get("model_key") or ""
        if face_name:
            raise HTTPException(status_code=403, detail=f"已识别到人脸「{face_name}」，但尚未绑定系统账号，请联系管理员。")
        raise HTTPException(status_code=403, detail="人脸已识别，但尚未绑定系统账号，请联系管理员。")
    if not binding.get("enabled", True):
        raise HTTPException(status_code=403, detail="账号已被禁用，请联系管理员。")

    session = auth_service.session_for_username(binding["username"])
    if session is None:
        raise HTTPException(status_code=403, detail="绑定账号不可用，请联系管理员。")
    return session


@router.post("/logout")
def sign_out(authorization: Optional[str] = Header(default=None)) -> Dict[str, str]:
    token = None
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1]
    auth_service.logout(token)
    return {"status": "ok"}


@router.get("/me")
def me(user: Dict[str, str] = Depends(get_current_user)) -> Dict[str, str]:
    return user


# ---- 账号管理（仅管理员） ----

@router.get("/accounts")
def list_accounts(_: Dict[str, str] = Depends(get_admin)) -> Dict[str, Any]:
    return {"items": auth_service.list_accounts()}


@router.post("/accounts")
def create_account(
    req: AccountCreateRequest, _: Dict[str, str] = Depends(get_admin)
) -> Dict[str, Any]:
    try:
        return auth_service.create_account(
            username=req.username,
            password=req.password,
            display_name=req.display_name,
            role=req.role,
            student_no=req.student_no,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/accounts/{username}/toggle")
def toggle_account(
    username: str,
    req: AccountToggleRequest,
    _: Dict[str, str] = Depends(get_admin),
) -> Dict[str, str]:
    if not auth_service.set_enabled(username, req.enabled):
        raise HTTPException(status_code=404, detail="账号不存在。")
    return {"status": "ok"}


@router.delete("/accounts/{username}")
def delete_account(
    username: str, _: Dict[str, str] = Depends(get_admin)
) -> Dict[str, str]:
    try:
        if not auth_service.delete_account(username):
            raise HTTPException(status_code=404, detail="账号不存在。")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"status": "ok"}


# ---- 人脸绑定管理（仅管理员） ----


@router.get("/accounts/{username}/face")
def face_binding(
    username: str, _: Dict[str, str] = Depends(get_admin)
) -> Dict[str, Any]:
    """查询账号人脸绑定情况与可用身份模型列表。"""
    binding = FaceRepository.get_binding_by_user(username)
    options = FaceService.status()
    return {"binding": binding, "models": options["models"], "ready": options["ready"],
            "message": options["message"]}


@router.post("/accounts/{username}/face")
def bind_face(
    username: str,
    req: FaceBindRequest,
    _: Dict[str, str] = Depends(get_admin),
) -> Dict[str, Any]:
    """绑定 / 更新人脸模型：核验样张单人清晰后落盘并写入绑定关系。"""
    data, error = FaceService.decode_image(req.image)
    if error:
        raise HTTPException(status_code=400, detail=error)

    ok, message, detection = FaceService.verify_sample(data, req.model_key)
    if not ok:
        raise HTTPException(status_code=400, detail=message)

    sample_path = FaceService.save_sample(username, req.model_key, data)
    bound, msg, old_sample = FaceRepository.bind(
        username, req.model_key, req.face_label, sample_path
    )
    if not bound:
        FaceService.remove_sample(sample_path)
        raise HTTPException(status_code=400, detail=msg)
    if old_sample:
        FaceService.remove_sample(old_sample)
    return {"status": "ok", "message": msg}


@router.delete("/accounts/{username}/face")
def unbind_face(
    username: str, _: Dict[str, str] = Depends(get_admin)
) -> Dict[str, Any]:
    """解除账号人脸绑定，并清理样张文件。"""
    ok, message, sample_path = FaceRepository.unbind(username)
    if not ok:
        raise HTTPException(status_code=404, detail=message)
    FaceService.remove_sample(sample_path)
    return {"status": "ok", "message": message}


@router.get("/accounts/{username}/face/sample")
def face_sample(
    username: str, _: Dict[str, str] = Depends(get_admin)
) -> FileResponse:
    """返回账号人脸样张图片（路径限定在样本目录内）。"""
    binding = FaceRepository.get_binding_by_user(username)
    if not binding or not binding.get("sample_path"):
        raise HTTPException(status_code=404, detail="暂无人脸样张。")
    absolute = FaceService.sample_abs_path(binding["sample_path"])
    if not absolute:
        raise HTTPException(status_code=404, detail="样张文件不存在。")
    return FileResponse(absolute, media_type="image/jpeg")
