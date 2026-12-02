"""Tests for Steam Launch Options wiring (no real Steam config touched)."""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
TOOL = SRC / "linux" / "tools" / "steam_launch_options.py"

FIXTURE = '''"UserLocalConfigStore"
{
\t"Software"
\t{
\t\t"Valve"
\t\t{
\t\t\t"Steam"
\t\t\t{
\t\t\t\t"apps"
\t\t\t\t{
\t\t\t\t\t"1366800"
\t\t\t\t\t{
\t\t\t\t\t\t"LastPlayed"\t\t"1"
\t\t\t\t\t}
\t\t\t\t}
\t\t\t}
\t\t}
\t}
}
'''

FIXTURE_WITH_OPTIONS = FIXTURE.replace(
    '\t\t\t\t\t\t"LastPlayed"\t\t"1"\n',
    '\t\t\t\t\t\t"LaunchOptions"\t\t"mangohud %command% -vulkan"\n'
    '\t\t\t\t\t\t"LastPlayed"\t\t"1"\n',
)


def load_module():
    spec = importlib.util.spec_from_file_location("steam_launch_options", TOOL)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(mod)
    return mod


def setup(tmp: Path, text: str):
    cfg = tmp / ".local/share/Steam/userdata/111/config/localconfig.vdf"
    cfg.parent.mkdir(parents=True)
    cfg.write_text(text)
    os.environ["HOME"] = str(tmp)
    mod = load_module()
    mod.steam_running = lambda: False
    return mod, cfg


def call(mod, cfg, *args):
    old_argv = sys.argv
    sys.argv = ["steam_launch_options.py", *args, "--profile", "111"]
    try:
        return mod.main()
    finally:
        sys.argv = old_argv


def test_install_adds_one_line_and_keeps_indentation(tmp_path: Path):
    mod, cfg = setup(tmp_path, FIXTURE)
    assert call(mod, cfg, "--install") == 0
    out = cfg.read_text()
    assert '"LaunchOptions"\t\t"/mnt' in out or '"LaunchOptions"\t\t"' in out
    assert '\t\t\t\t\t\t"LastPlayed"\t\t"1"' in out
    assert out.count("LaunchOptions") == 1
    sidecar = mod.read_sidecar(cfg)
    assert sidecar["original"] is None


def test_existing_wrapper_is_preserved(tmp_path: Path):
    mod, cfg = setup(tmp_path, FIXTURE_WITH_OPTIONS)
    assert call(mod, cfg, "--install") == 0
    val = mod.current_value(cfg.read_text())
    assert val and val.startswith("mangohud ") and "%command%" not in val
    assert val.endswith(" -vulkan")
    assert mod.read_sidecar(cfg)["original"] == "mangohud %command% -vulkan"


def test_redirect_preserves_wrapper_and_keeps_proton(tmp_path: Path):
    mod, cfg = setup(tmp_path, FIXTURE_WITH_OPTIONS)
    assert call(mod, cfg, "--redirect") == 0
    val = mod.current_value(cfg.read_text())
    assert val and val.startswith("mangohud ")
    assert "steam_redirect.sh" in val and "%command%" in val and val.endswith(" -vulkan")


def test_repeated_install_keeps_original_sidecar(tmp_path: Path):
    mod, cfg = setup(tmp_path, FIXTURE_WITH_OPTIONS)
    assert call(mod, cfg, "--install") == 0
    first = mod.read_sidecar(cfg)["original"]
    assert call(mod, cfg, "--install") == 0
    assert mod.read_sidecar(cfg)["original"] == first


def test_remove_restores_original(tmp_path: Path):
    mod, cfg = setup(tmp_path, FIXTURE_WITH_OPTIONS)
    assert call(mod, cfg, "--install") == 0
    assert call(mod, cfg, "--remove") == 0
    assert mod.current_value(cfg.read_text()) == "mangohud %command% -vulkan"


def test_dry_run_writes_nothing(tmp_path: Path):
    mod, cfg = setup(tmp_path, FIXTURE_WITH_OPTIONS)
    before = cfg.read_text()
    assert call(mod, cfg, "--install", "--dry-run") == 0
    assert cfg.read_text() == before
    assert not mod.sidecar(cfg).exists()


def test_steam_running_refuses(tmp_path: Path):
    mod, cfg = setup(tmp_path, FIXTURE)
    mod.steam_running = lambda: True
    assert call(mod, cfg, "--install") == 1
    assert cfg.read_text() == FIXTURE


def test_no_appid_block_refuses(tmp_path: Path):
    mod, cfg = setup(tmp_path, FIXTURE.replace("1366800", "9999999"))
    assert call(mod, cfg, "--install") == 1


def test_remove_without_sidecar_refuses(tmp_path: Path):
    mod, cfg = setup(tmp_path, FIXTURE_WITH_OPTIONS)
    assert call(mod, cfg, "--remove") == 1
    assert cfg.read_text() == FIXTURE_WITH_OPTIONS


def test_vdf_escaping_of_backslashes():
    mod = load_module()
    out = mod.set_option(FIXTURE, r"C:\dir\launch.sh")
    assert r'C:\\dir\\launch.sh' in out
    assert mod.current_value(out) == r"C:\dir\launch.sh"


def test_only_one_line_changes_outside_block_untouched(tmp_path: Path):
    mod, cfg = setup(tmp_path, FIXTURE)
    before = cfg.read_text()
    assert call(mod, cfg, "--install") == 0
    after = cfg.read_text()
    vb, va = mod.appid_block(before), mod.appid_block(after)
    assert before[:vb[0]] == after[:va[0]]
    assert before[vb[1]:] == after[va[1]:]
