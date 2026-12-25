import os
from pathlib import Path

from app.shared.executables import find_executable


def test_find_executable_prefers_configured_and_falls_back(tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    filename = "demo-tool.exe" if os.name == "nt" else "demo-tool"
    executable = bin_dir / filename
    executable.write_text("", encoding="utf-8")
    executable.chmod(0o755)

    def same_path(found: str | None) -> bool:
        return found is not None and Path(found).resolve() == executable.resolve()

    assert same_path(find_executable("demo-tool", str(executable)))

    monkeypatch.setenv("PATH", "")
    assert same_path(find_executable("demo-tool", extra_paths=[str(bin_dir)]))
    assert same_path(find_executable("demo-tool", candidates=[executable]))
    assert find_executable("missing-tool-for-test", extra_paths=[str(bin_dir)]) is None
