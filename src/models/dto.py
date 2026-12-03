# -*- coding: utf-8 -*-
"""接口请求/响应 DTO 模型。"""

from typing import Optional

from pydantic import BaseModel, Field


class AskRequest(BaseModel):
    """前端问答请求。"""

    question: str
    session_id: Optional[str] = None


class LoginRequest(BaseModel):
    """登录请求。本地演示使用静态账号。"""

    username: str
    password: str
    role: Optional[str] = None


class PromptSaveRequest(BaseModel):
    """新建/保存一条提示词任务文档。"""

    title: str
    task_id: Optional[str] = None
    content: str
    summary: Optional[str] = ""
    tags: list[str] = Field(default_factory=list)


class PromptRecord(BaseModel):
    """提示词任务文档记录。"""

    task_id: str
    title: str
    summary: str
    tags: list[str]
    content: str
    updated_at: str
    created_at: str


class AccountCreateRequest(BaseModel):
    """后台新增账号请求。"""

    username: str
    password: str
    display_name: str = ""
    role: str = "student"
    student_no: str = ""


class AccountToggleRequest(BaseModel):
    """启用/停用账号请求。"""

    enabled: bool


class FaceLoginRequest(BaseModel):
    """人脸登录请求：图像帧 base64（dataURL 或纯 base64）。"""

    image: str = ""


class FaceBindRequest(BaseModel):
    """后台绑定人脸模型请求。"""

    model_key: str
    face_label: str = ""
    image: str = ""


class EduQueryRequest(BaseModel):
    """只读教务查询请求：按学号查学籍 / 成绩。"""

    student_no: str
    record_type: str = "all"  # status / grades / all

