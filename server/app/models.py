"""集中注册全部 SQLAlchemy 模型，供 Alembic 和建表使用。"""

from app.modules.admin.models import AdminAuditEvent
from app.modules.apis.models import ApiCallHistory, ApiRequest
from app.modules.attachments.models import Attachment
from app.modules.auth.models import ApiToken, User, UserSession
from app.modules.backup.models import WorkspaceBackup
from app.modules.changes.models import SyncLog
from app.modules.commands.models import QuickCommand
from app.modules.diagrams.models import Diagram
from app.modules.jobs.models import Job
from app.modules.notebook.models import NotebookDiagram, NotebookFolder, NotebookItem, NotebookNote
from app.modules.notes.models import Note, NoteTemplateSet
from app.modules.projects.models import Project, ProjectAgents, ProjectGitHistory
from app.modules.rag.models import Chunk
from app.modules.settings.models import WorkspaceSettings
from app.modules.skills.models import Skill
from app.modules.todos.models import Todo
from app.modules.vault.models import Vault, VaultItem
from app.modules.wiki.models import ProjectWiki, ProjectWikiState

__all__ = [
    "AdminAuditEvent",
    "ApiCallHistory",
    "ApiRequest",
    "ApiToken",
    "Attachment",
    "Chunk",
    "Diagram",
    "Job",
    "Note",
    "NotebookDiagram",
    "NotebookFolder",
    "NotebookNote",
    "NotebookItem",
    "NoteTemplateSet",
    "Project",
    "ProjectAgents",
    "ProjectGitHistory",
    "ProjectWiki",
    "ProjectWikiState",
    "QuickCommand",
    "Skill",
    "SyncLog",
    "Todo",
    "User",
    "UserSession",
    "Vault",
    "VaultItem",
    "WorkspaceBackup",
    "WorkspaceSettings",
]
