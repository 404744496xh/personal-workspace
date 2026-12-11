from app.schemas.common import ApiModel


class BackupCounts(ApiModel):
    todos: int
    projects: int
    commands: int
    notes: int
    skills: int
    project_agents: int
    project_git: int = 0


class AiTestRequest(ApiModel):
    base_url: str
    model: str
    api_key: str


class AiTestResult(ApiModel):
    ok: bool
    model: str
    latency_ms: int
    reply: str


class AiImportRow(ApiModel):
    project: str = ""
    module: str = ""
    title: str
    detail: str | None = None
    created_at: str | None = None
    reporter: str | None = None


class AiImportResponse(ApiModel):
    rows: list[AiImportRow]


class AiImportRequest(ApiModel):
    text: str | None = None
    project: str | None = None
