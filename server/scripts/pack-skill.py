"""把一个本机技能目录打包成工作台能导入的 zip。

用法：
    uv run python scripts/pack-skill.py <技能目录> [输出 zip]

只做打包，不上传；上传用：
    curl -H "Authorization: Bearer $TOKEN" -F "file=@out.zip" \
      "http://127.0.0.1:8765/api/v1/skills?overwrite=true"
"""

import os
import sys
import zipfile
from pathlib import Path

# 与本机运行时无关的垃圾，不带进包
SKIP_DIRS = {"__pycache__", "node_modules", ".git", ".venv"}
SKIP_FILES = {".DS_Store"}


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    root = Path(sys.argv[1]).expanduser().resolve()
    if not (root / "SKILL.md").is_file():
        raise SystemExit(f"{root} 下没有 SKILL.md")
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else root.parent / f"{root.name}.zip"
    out = out.resolve()
    total = 0
    count = 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for base, dirs, files in os.walk(root):
            dirs[:] = [item for item in dirs if item not in SKIP_DIRS]
            for name in files:
                if name in SKIP_FILES:
                    continue
                full = Path(base) / name
                rel = full.relative_to(root).as_posix()
                archive.write(full, rel)
                total += full.stat().st_size
                count += 1
    print(f"{out} | {count} files | {total / 1048576:.1f} MB raw | {out.stat().st_size / 1048576:.1f} MB zip")


if __name__ == "__main__":
    main()
