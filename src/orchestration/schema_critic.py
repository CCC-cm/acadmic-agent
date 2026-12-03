# -*- coding: utf-8 -*-
"""结构化输出校验：Pydantic 结构合法性核验。"""

from typing import Any, Dict, Type

from pydantic import BaseModel, ValidationError

from src.schemas import ServiceGuide


def validate_with_schema(schema: Type[BaseModel], answer: Dict[str, Any]) -> Dict[str, Any]:
    """用指定模型校验字典结构。"""
    try:
        schema.model_validate(answer)
        return {"approved": True, "issues": "", "schema": schema.__name__}
    except ValidationError as exc:
        return {"approved": False, "issues": str(exc), "schema": schema.__name__}


def validate_service_guide(answer: Dict[str, Any]) -> Dict[str, Any]:
    """校验问答结果是否符合 ServiceGuide 结构。"""
    return validate_with_schema(ServiceGuide, answer)
