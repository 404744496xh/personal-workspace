"""路由装配：业务 API 前缀路由与 /workspace/api 页面网关路由。"""

from fastapi import APIRouter

from app.modules.apis import router as apis
from app.modules.attachments import images
from app.modules.attachments import router as attachments
from app.modules.auth import router as auth
from app.modules.backup import router as backup
from app.modules.changes import router as changes
from app.modules.commands import router as commands
from app.modules.diagrams import router as diagrams
from app.modules.notebook import router as notebook
from app.modules.notes import router as notes
from app.modules.projects import router as projects
from app.modules.rag import router as rag
from app.modules.reports import router as reports
from app.modules.search import router as search
from app.modules.settings import router as settings
from app.modules.skills import router as skills
from app.modules.todos import router as todos
from app.modules.toolbox import router as toolbox
from app.modules.vault import router as vault
from app.modules.wiki import router as wiki

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(projects.router)
api_router.include_router(todos.router)
api_router.include_router(notes.router)
api_router.include_router(notebook.router)
api_router.include_router(diagrams.router)
api_router.include_router(wiki.router)
api_router.include_router(commands.router)
api_router.include_router(apis.router)
api_router.include_router(skills.router)
api_router.include_router(search.router)
api_router.include_router(changes.router)
api_router.include_router(backup.router)
api_router.include_router(attachments.api_router)
api_router.include_router(rag.router)
api_router.include_router(reports.router)
api_router.include_router(vault.router)
api_router.include_router(images.router)
api_router.include_router(toolbox.router)

pages_router = APIRouter()
pages_router.include_router(settings.pages_router)
pages_router.include_router(notes.pages_router)
pages_router.include_router(reports.pages_router)
