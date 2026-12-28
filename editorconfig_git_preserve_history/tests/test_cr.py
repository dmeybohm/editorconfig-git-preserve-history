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
    main.store_changes('sample', b'a\rb\nc\n', b'a\nb\nc\r')
    assert changes['first'].line_numbers_for_file('sample') == {0: True}
    assert changes['second'].line_numbers_for_file('sample') == {2: True}


def test_cr_conversion_across_commits(tmpdir, monkeypatch):
    path = Path(str(tmpdir)) / 'sample.txt'
    path.write_bytes(b'a\n\nb\r\n')
    monkeypatch.setattr(main, 'changes_by_commit', {})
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
