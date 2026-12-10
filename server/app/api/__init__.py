from fastapi import APIRouter

from app.api import (
    auth,
    backup,
    changes,
    commands,
    images,
    notes,
    projects,
    search,
    skills,
    todos,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(projects.router)
api_router.include_router(todos.router)
api_router.include_router(notes.router)
api_router.include_router(commands.router)
api_router.include_router(skills.router)
api_router.include_router(search.router)
api_router.include_router(changes.router)
api_router.include_router(backup.router)
api_router.include_router(images.router)
