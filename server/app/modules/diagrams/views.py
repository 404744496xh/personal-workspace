"""图表的响应模型转换。"""

from app.core.db import isoformat
from app.modules.diagrams.models import Diagram
from app.modules.diagrams.schemas import DiagramSummaryView, DiagramView


def diagram_view(diagram: Diagram) -> DiagramView:
    return DiagramView(
        name=diagram.name,
        title=diagram.title,
        scene=diagram.scene or "",
        project=diagram.project,
        module=diagram.module,
        todos=list(diagram.todos or []),
        purpose="work",
        updated_at=isoformat(diagram.updated_at) or "",
    )


def diagram_summary_view(diagram: Diagram) -> DiagramSummaryView:
    return DiagramSummaryView(
        name=diagram.name,
        title=diagram.title,
        project=diagram.project,
        module=diagram.module,
        todos=list(diagram.todos or []),
        purpose="work",
        updated_at=isoformat(diagram.updated_at) or "",
    )
