
from typing import Literal, Optional

from pydantic import BaseModel, Field


class Advisory(BaseModel):
    """拒答时附带的参考建议区块：来自通用政策要点或他校公开样例，非本校规定。"""

    available: bool = Field(default=False, description="是否提供了参考建议")
    materials: list[str] = Field(default_factory=list, description="参考样例中的常见材料")
    steps: list[str] = Field(default_factory=list, description="参考样例中的常见办理环节")
    sources: list[str] = Field(default_factory=list, description="参考资料标题列表")
    disclaimer: str = Field(default="", description="非本校规定的免责与提示说明")


class Citation(BaseModel):
    """政策引用信息。"""

    doc: str = Field(description="政策文件名")
    section: str = Field(description="政策文件中的段落或章节")
    quote: str = Field(description="能够支持回答的政策原文")


class ServiceGuide(BaseModel):
    """教务政策问答与办事引导的结构化输出。"""

    question: str = Field(description="用户的原始诉求")
    reply_type: Literal["policy", "guide"] = Field(
        default="policy",
        description="回复类型：policy=政策问答（简述结论并附政策文件）；guide=办事指引（给出材料、步骤、部门、时限）",
    )
    answer_summary: str = Field(description="回答结论摘要")
    required_materials: list[str] = Field(
        description="办理所需材料；没有明确材料时使用空列表"
    )
    steps: list[str] = Field(
        description="办理步骤，按顺序排列；没有明确步骤时使用空列表"
    )
    responsible_dept: str = Field(description="责任部门；无法确认时说明需人工核实")
    time_limit: str = Field(
        description="办理时限，必须来自政策原文；无依据时填写空字符串"
    )
    citations: list[Citation] = Field(description="政策引用列表")
    coverage: Literal["covered", "not_covered"] = Field(
        description="政策覆盖状态"
    )
    final_status: Literal["answered", "escalate_human"] = Field(
        description="最终处理状态"
    )
    advisory: Optional[Advisory] = Field(
        default=None, description="拒答时附带的非本校参考建议，与本校结论分离"
    )
