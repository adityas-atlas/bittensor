import subprocess
import sys

import pytest
from test_judge import FULL, SPACE, patched

from graft.export import build_wheel, write_pack
from graft.judge import Rejected
from graft.slot import Slot


def test_wheel_installs_with_pip_and_is_reproducible(tmp_path):
    slot = Slot("jinja2-2.11.3-xmlattr")
    files = patched(slot, FULL, "_attr_key_re")
    wheel = write_pack(slot, files, tmp_path)
    first = wheel.read_bytes()
    assert build_wheel(slot, files, tmp_path).read_bytes() == first
    target = tmp_path / "site"
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--no-deps", "--no-index", "--target", target, wheel],
                   check=True)
    assert "_attr_key_re" in (target / "jinja2" / "filters.py").read_text()
    assert (target / "Jinja2-2.11.3+graft.1.dist-info").is_dir()


def test_rejected_patch_is_never_exported(tmp_path):
    slot = Slot("jinja2-2.11.3-xmlattr")
    with pytest.raises(Rejected):
        write_pack(slot, patched(slot, SPACE.replace("s\"", "0\""), "_space_re"), tmp_path)
    assert not list(tmp_path.iterdir())
