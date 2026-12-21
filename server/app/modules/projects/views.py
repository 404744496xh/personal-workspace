"""项目的响应模型转换。"""

from app.core.db import isoformat
from app.modules.projects.models import Project
from app.modules.projects.schemas import (
    ProjectEnvironment,
    ProjectView,
    Repository,
    StatusChangeView,
    default_environments,
)
from app.modules.projects.status import normalize_status, status_of
from app.shared.text import normalize_source


def project_view(project: Project) -> ProjectView:
    history = [
        StatusChangeView(
            status=normalize_status(item.get("status")),
            started_at=item.get("startedAt"),
        )
        for item in (project.status_history or [])
        if isinstance(item, dict) and item.get("status")
    ]
    if not history:
        history = [
            StatusChangeView(status=status_of(project), started_at=isoformat(project.created_at))
        ]
    environments = project.environments if project.environments is not None else default_environments()
    return ProjectView(
        name=project.name,
        title=project.title,
        modules=list(project.modules or []),
        status=status_of(project),
        note=project.note,
        environments=[
            ProjectEnvironment(**item)
            for item in environments
            if isinstance(item, dict) and item.get("name")
        ],
        swagger_url=project.swagger_url,
        repos=[
            Repository(**item)
            for item in (project.repos or [])
            if isinstance(item, dict)
        ],
        tags=list(project.tags or []),
        status_history=history,
        source=normalize_source(project.source),
        report_excluded=bool(project.report_excluded),
    )
