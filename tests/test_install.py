import subprocess
import sys

import pytest

from feeluown.cli.install import gen_for_mac


@pytest.mark.skipif(sys.platform == 'win32', reason='requires Bash')
@pytest.mark.parametrize('home_name', ['user', 'Test User'])
def test_mac_launcher_uses_generating_python(tmp_path, monkeypatch, home_name):
    home = tmp_path / home_name
    desktop = home / 'Desktop'
    desktop.mkdir(parents=True)
    monkeypatch.setenv('HOME', str(home))

    python = tmp_path / "User's $env" / 'python'
    python.parent.mkdir()
    python.write_text('#!/bin/sh\nprintf "%s\\n" "$@"\n')
    python.chmod(0o755)
    monkeypatch.setattr(sys, 'executable', str(python))
    gen_for_mac()

    # A different installation on PATH must not take precedence.
    other = tmp_path / 'feeluown'
    other.write_text('#!/bin/sh\nexit 1\n')
    other.chmod(0o755)
    launcher = desktop / 'FeelUOwn.app/Contents/MacOS/feeluown'
    args = subprocess.check_output([launcher], env={'PATH': str(tmp_path)}, text=True)
    assert args.splitlines() == ['-m', 'feeluown', '--log-to-file']
