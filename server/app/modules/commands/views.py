"""快捷命令的响应模型转换。"""

from app.modules.commands.models import QuickCommand
from app.modules.commands.schemas import QuickCommandView


def command_view(command: QuickCommand) -> QuickCommandView:
    return QuickCommandView(
        name=command.name,
        title=command.title,
        command=command.command,
        note=command.note,
        category=command.category,
        project=command.project,
        tags=list(command.tags or []),
    )
