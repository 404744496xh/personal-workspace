"""仓库扫描：大文件、深层关键文件与提示词预算覆盖。"""

from app.modules.wiki import repo_scan


def write(root, rel: str, text: str) -> None:
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def test_collect_keeps_large_files_and_late_definitions(tmp_path):
    root = tmp_path / "repo"
    views = "\n".join(
        [
            "from rest_framework import viewsets",
            *[
                f"VALUE_{index:04d} = 'xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx'"
                for index in range(1200)
            ],
            "",
            "class QYSViewSet(viewsets.ModelViewSet):",
            '    """契约锁电子签发起记录：主表 + 行表。"""',
            "",
            "    queryset = []",
            "    serializer_class = None",
            "",
            "    @action(detail=True, methods=['post'], url_path='create-e-sign')",
            "    def create_e_sign(self, request, *args, **kwargs):",
            '        """发起契约锁电子签。"""',
            "        return None",
            "",
            *[
                f"TAIL_VALUE_{index:04d} = 'xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx'"
                for index in range(1200)
            ],
            "",
            "class TailViewSet(viewsets.ModelViewSet):",
            '    """列表末尾的视图集。"""',
        ]
    )
    assert len(views.encode("utf-8")) > 120_000
    write(root, "plan/views.py", views)
    write(
        root,
        "plan/serializers.py",
        'class QYSSerializer:\n    """契约锁电子签序列化器。"""\n',
    )
    write(root, "plan/urls.py", '"""电子签路由。"""\nqys_urls = []\n')
    write(
        root,
        "utils/qys_api.py",
        '"""契约锁电子签开放平台对接工具。"""\n\ndef create_contract_draft(payload):\n    """创建合同草稿。"""\n',
    )
    write(root, "plan/tests.py", "def test_hidden():\n    assert False\n")
    write(root, "plan/migrations/0001_initial.py", "x = 1\n")
    write(root, "plan/__init__.py", "")

    snapshot = repo_scan.collect(root)

    assert "plan/views.py" in snapshot.excerpts
    excerpt = snapshot.excerpts["plan/views.py"]
    assert "QYSViewSet" in excerpt
    assert "create-e-sign" in excerpt
    assert "TailViewSet" in excerpt
    # serializers / urls / utils 不能因为深度惩罚被过滤掉
    assert "plan/serializers.py" in snapshot.excerpts
    assert "plan/urls.py" in snapshot.excerpts
    assert "utils/qys_api.py" in snapshot.excerpts
    # 测试、迁移和空包声明不占源码摘录
    assert "plan/tests.py" not in snapshot.excerpts
    assert "plan/migrations/0001_initial.py" not in snapshot.excerpts
    assert "plan/__init__.py" not in snapshot.excerpts

    outline = snapshot.outlines["plan/views.py"]
    assert "QYSViewSet" in outline
    assert "create-e-sign" in outline
    assert "契约锁电子签开放平台对接工具" in snapshot.outlines["utils/qys_api.py"]

    domain_files = repo_scan.files_under(snapshot, ["plan", "utils"])
    assert "plan/serializers.py" in domain_files
    assert "plan/urls.py" in domain_files
    assert "utils/qys_api.py" in domain_files


def test_context_text_allocates_budget_across_all_files():
    excerpts = {
        f"file{index}.py": f"HEAD-{index}\n" + "x" * 2400 + f"\nTAIL-{index}"
        for index in range(8)
    }

    text = repo_scan.context_text(excerpts, 2600)

    for index in range(8):
        assert f"### file{index}.py" in text
        assert f"HEAD-{index}" in text
        assert f"TAIL-{index}" in text
    assert "截断" in text


def test_outlines_text_covers_all_files_within_budget():
    outlines = {
        f"file{index}.py": "\n".join(f"L{n} def fn_{index}_{n}():" for n in range(40))
        for index in range(10)
    }

    text = repo_scan.outlines_text(outlines, 1600)

    for index in range(10):
        assert f"### file{index}.py" in text
    assert len(text) <= 1800
    assert "L0 def fn_0_0" in text
