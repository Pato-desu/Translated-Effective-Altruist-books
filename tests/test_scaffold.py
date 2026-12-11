import subprocess
import sys

from conftest import ROOT


def test_trivial():
    assert 1 + 1 == 2


def test_cli_help_lists_commands():
    out = subprocess.run([sys.executable, str(ROOT / "scripts" / "epub.py"), "--help"],
                         capture_output=True, text=True, check=True).stdout
    for cmd in ("check", "split", "merge", "qa", "audit", "unpack", "pack", "info"):
        assert cmd in out


def test_config_ratios():
    import config
    assert config.BATCH_CHARS == 8000 and config.LANGS["zh"]["length_ratio"] == (0.25, 0.6)
    assert config.slugify("Doing Good Better_ How Effective - X.epub") == "doing-good-better"


def test_readme_commands_exist():
    import re
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    for fn in ("README.md",):  # the command list lives only in the English README; the others link to it
        text = (root / fn).read_text(encoding="utf-8")
        scripts = set(re.findall(r"python scripts/(\w+\.py)", text))
        assert {"epub.py", "patch.py", "links.py", "consistency.py", "pdfread.py", "mdepub.py"} <= scripts, fn
        for s in scripts:
            assert (root / "scripts" / s).is_file(), f"{fn}: scripts/{s} missing"
