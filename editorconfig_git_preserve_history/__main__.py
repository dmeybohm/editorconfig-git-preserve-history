#!/usr/bin/env python3
import os
import re
import sys
from enum import Enum, auto

from editorconfig import get_properties, EditorConfigError

from . import git
from .change import Change, ChangesByCommit
from .util import get_contents_binary, run
from .replace import format_lines, FILE_ENCODING

changes_by_commit = {}  # type: ChangesByCommit


class LineBoundaries(Enum):
    """
    Whether a file still splits into the same lines once only some of them are formatted.
    """
    STABLE = auto()
    MAY_SHIFT = auto()


def store_changes(change_file: str, old_lines: list[bytes], new_lines: list[bytes]) -> LineBoundaries:
    """
    Store changed line numbers and report how the file's line boundaries hold up.
    """
    blame = run(['git', 'blame', change_file], encoding=FILE_ENCODING)
    # Git starts a new blame record only after LF, even in mixed-ending files.
    boundaries = LineBoundaries.STABLE
    blame_index = 0
    for line_number, old_line in enumerate(old_lines):
        line = blame[blame_index]
        if old_line.endswith(b'\n'):
            blame_index += 1
        if old_line.endswith(b'\r') or new_lines[line_number].endswith(b'\r'):
            boundaries = LineBoundaries.MAY_SHIFT
        if old_line == new_lines[line_number]:
            continue
        match = re.match(r'^(\S+)', line)
        if not match:
            print("Bad match:" + str(len(line)))
            raise RuntimeError("Bad match in git blame")
        commit = match.group()
        if re.fullmatch(r'\^?0+', commit):
            sys.exit(f'{change_file}:{line_number + 1}: git blame found an uncommitted line. '
                     'Commit or stash your changes and retry.')
        if commit not in changes_by_commit:
            changes_by_commit[commit] = Change()
        changes_by_commit[commit].add_change(change_file, line_number)
    return boundaries


def generate_changes(editorconfig: dict, abspath: str, relpath: str) -> tuple[list[bytes], list[bytes]] | None:
    old_lines = get_contents_binary(abspath).splitlines(keepends=True)
    new_lines = format_lines(editorconfig, old_lines)
    if old_lines == new_lines:
        return None
    print("Changing " + relpath)
    return old_lines, new_lines


def find_and_write_commits():
    if git.has_changes():
        print("You have modified files!\n\n")
        print("Only run this script on a pristine tree.")
        sys.exit(1)
    file_lines = {}
    file_configs = {}
    try:
        for change_file in git.list_text_files():
            if not change_file:
                continue
            abspath = os.path.abspath(change_file)
            try:
                editorconfig = get_properties(abspath)
                lines = generate_changes(editorconfig, abspath, change_file)
            except (EditorConfigError, UnicodeDecodeError) as error:
                sys.exit(f'Invalid .editorconfig for {change_file}: {error}')
            if lines is None:
                continue
            if store_changes(abspath, *lines) is LineBoundaries.MAY_SHIFT:
                file_lines[abspath] = lines
            else:
                # Reuse the validated settings when writing each commit.
                file_configs[abspath] = editorconfig
        changes_sorted = Change.sort_by_date(changes_by_commit)
    finally:
        changes_by_commit.clear()
    for commit, gitinfo, change in changes_sorted:
        for change_file in change.files():
            line_numbers = change.line_numbers_for_file(change_file)
            # A CR beside a newly blank LF line looks like a single CRLF.
            # Keep using the source line numbers throughout the commit sequence.
            if change_file in file_lines:
                current, target = file_lines[change_file]
                for index in line_numbers:
                    current[index] = target[index]
            else:
                source = get_contents_binary(change_file).splitlines(keepends=True)
                current = format_lines(file_configs[change_file], source, line_numbers)
            with open(change_file, 'wb') as f:
                try:
                    f.writelines(current)
                except IOError as e:
                    print("Error writing "+change_file)
                    raise e
        gitinfo.impersonate_and_write_commit(change.files())


if __name__ == "__main__":
    find_and_write_commits()
