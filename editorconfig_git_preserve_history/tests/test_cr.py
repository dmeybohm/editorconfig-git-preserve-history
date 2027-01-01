import os
import subprocess
from pathlib import Path
from unittest.mock import Mock

from editorconfig_git_preserve_history import __main__ as main
from editorconfig_git_preserve_history.replace import replace_editorconfig


def test_cr_conversion(tmpdir):
    path = Path(str(tmpdir)) / 'sample.txt'
    config = {'end_of_line': 'cr', 'insert_final_newline': True,
              'trim_trailing_whitespace': True}
    for source in (b'a \r\nb\nc', b'a\rb\rc\r'):
        path.write_bytes(source)
        assert replace_editorconfig(config, str(path)) == (source, b'a\rb\rc\r')

    path.write_bytes(b'a\r\nb\n')
    _, result = replace_editorconfig(config, str(path), {1: True})
    assert result == b'a\r\nb\r'

    path.write_bytes(b'a \nlast')
    config.update(insert_final_newline='false', trim_trailing_whitespace='false')
    _, result = replace_editorconfig(config, str(path))
    assert result == b'a \rlast'


def test_cr_blame_uses_git_line_boundaries(monkeypatch):
    changes = {}
    monkeypatch.setattr(main, 'changes_by_commit', changes)
    monkeypatch.setattr(main, 'run', Mock(return_value=['first ...', 'second ...']))
    boundaries = main.store_changes('sample', [b'a\r', b'b\n', b'c\n'], [b'a\n', b'b\n', b'c\r'])
    assert boundaries is main.LineBoundaries.MAY_SHIFT
    assert changes['first'].line_numbers_for_file('sample') == {0: True}
    assert changes['second'].line_numbers_for_file('sample') == {2: True}
    assert main.store_changes('sample', [b'a \n'], [b'a\n']) is main.LineBoundaries.STABLE


def test_cr_conversion_across_commits(tmpdir, monkeypatch):
    path = Path(str(tmpdir)) / 'sample.txt'
    path.write_bytes(b'a\n\nb\r\n')
    monkeypatch.setattr(main, 'changes_by_commit', {})
    monkeypatch.setattr(main.git, 'current_branch', lambda: 'feature')
    monkeypatch.setattr(main.git, 'has_changes', lambda: False)
    monkeypatch.setattr(main.git, 'list_text_files', lambda: [str(path)])
    monkeypatch.setattr(main, 'get_properties', lambda p: {'end_of_line': 'cr'})
    blame = ['first ...', 'second ...', 'first ...']
    monkeypatch.setattr(main, 'run', Mock(return_value=blame))
    snapshots = []

    def sorted_changes(changes):
        writer = Mock()
        writer.impersonate_and_write_commit.side_effect = (
            lambda files: snapshots.append(path.read_bytes()))
        return [(key, writer, changes[key]) for key in ('first', 'second')]

    monkeypatch.setattr(main.Change, 'sort_by_date', sorted_changes)
    main.find_and_write_commits()
    assert snapshots == [b'a\r\nb\r', b'a\r\rb\r']


def test_blame_after_formatting(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv('GIT_CONFIG_GLOBAL', os.devnull)
    monkeypatch.setenv('GIT_CONFIG_NOSYSTEM', '1')

    def git(*args):
        return subprocess.check_output(['git', *args])

    git('init', '-q')
    # The tool refuses to run on master/main, and the initial branch name
    # depends on the user's git configuration.
    git('symbolic-ref', 'HEAD', 'refs/heads/feature')
    git('config', 'user.name', 'First')
    git('config', 'user.email', 'first@example.org')
    git('config', 'core.autocrlf', 'false')
    path = tmp_path / 'sample'
    cr_path = tmp_path / 'cr-sample'
    (tmp_path / '.editorconfig').write_text(
        'root = true\n[*]\ntrim_trailing_whitespace = true\n[cr-sample]\nend_of_line = cr\n')
    path.write_bytes(b'header\na\r \n')
    cr_path.write_bytes(b'a\n')
    git('add', '.')
    git('commit', '-qm', 'First lines', '--date=2020-01-01T00:00:00Z')
    git('config', 'user.name', 'Second')
    git('config', 'user.email', 'second@example.org')
    path.write_bytes(b'header\na\r \nb \n')
    cr_path.write_bytes(b'a\nb\n')
    git('commit', '-qam', 'Second lines', '--date=2020-01-02T00:00:00Z')
    before = git('rev-parse', 'HEAD').decode().strip()

    main.find_and_write_commits()

    assert git('log', '--reverse', '--format=%an', before + '..HEAD').splitlines() == [
        b'First', b'Second']
    assert git('show', 'HEAD~1:sample') == b'header\na\r\nb \n'
    assert path.read_bytes() == b'header\na\r\nb\n'
    assert cr_path.read_bytes() == b'a\rb\r'
    blame = git('blame', '--line-porcelain', 'cr-sample').split(b'\n')
    assert [line for line in blame if line.startswith(b'author ')] == [b'author Second']
