"""本地文件存储：上传图片、技能包、备份都落在 WORKSPACE_DATA_DIR 下。

只接受相对路径，并校验解析后仍在根目录内，避免路径穿越。
"""

from pathlib import Path


class Storage:
    def __init__(self, root: str) -> None:
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def resolve(self, *parts: str) -> Path:
        target = self.root.joinpath(*parts).resolve()
        if self.root != target and self.root not in target.parents:
            raise ValueError("非法的存储路径")
        return target

    def write(self, relative: str, data: bytes) -> Path:
        target = self.resolve(relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return target

    def read(self, relative: str) -> bytes:
        return self.resolve(relative).read_bytes()

    def exists(self, relative: str) -> bool:
        return self.resolve(relative).exists()

    def delete(self, relative: str) -> None:
        target = self.resolve(relative)
        if target.is_file():
            target.unlink()
        elif target.is_dir():
            for child in sorted(target.rglob("*"), reverse=True):
                if child.is_file():
                    child.unlink()
                else:
                    child.rmdir()
            target.rmdir()
