"""报告生成接口的对外模型。"""

from pydantic import ConfigDict, Field

from app.core.schemas import ApiModel


class ReportRequest(ApiModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "view": "week",
                "start": "2026-12-14",
                "end": "2026-12-20",
                "modelId": "",
            }
        }
    )

    view: str = Field(min_length=1, description="报告类型：week 周报 / month 月报 / year 年终总结")
    start: str = Field(min_length=1, description="统计开始日期（YYYY-MM-DD）")
    end: str = Field(min_length=1, description="统计结束日期（YYYY-MM-DD），与 start 间隔不超过 366 天")
    # 可选：本次报告临时使用哪个模型；不传用设置里报告功能指定的模型，未指定用当前模型
    model_id: str | None = Field(
        default=None, max_length=64, description="本次报告临时使用的 AI 模型 id；不传按设置里 report 功能分配 / 当前模型"
    )


class ReportResponse(ApiModel):
    title: str = Field(description="报告标题")
    content: str = Field(description="Markdown 报告正文")
    todo: str = Field(default="", description="报告里提取的后续待办说明（无则为空串）")
