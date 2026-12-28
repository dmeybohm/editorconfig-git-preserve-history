#!/usr/bin/env python3
import os
import re
import sys

from editorconfig import get_properties, EditorConfigError

from . import git
from .change import Change, ChangesByCommit
from .util import run
from .replace import replace_editorconfig, FILE_ENCODING

changes_by_commit = {}  # type: ChangesByCommit


def store_changes(change_file: str, old_contents: bytes, new_contents: bytes):
    old_lines = old_contents.splitlines(keepends=True)
    new_lines = new_contents.splitlines(keepends=True)
    blame = run(['git', 'blame', change_file], encoding=FILE_ENCODING)
    # Git starts a new blame record only after LF, even in mixed-ending files.
    blame_index = 0
    for line_number, old_line in enumerate(old_lines):
        line = blame[blame_index]
        if old_line.endswith(b'\n'):
            blame_index += 1
        if old_line == new_lines[line_number]:
            continue
        match = re.match(r'^(\S+)', line)
        if not match:
            print("Bad match:" + str(len(line)))
            raise RuntimeError("Bad match in git blame")
        commit = match.group()
        if commit not in changes_by_commit:
            changes_by_commit[commit] = Change()
        changes_by_commit[commit].add_change(change_file, line_number)


def generate_changes(editorconfig: dict, abspath: str, relpath: str):
    old_contents, new_contents = replace_editorconfig(editorconfig, abspath)
    if new_contents == old_contents:
        # no changes:
        return
    print("Changing " + relpath)
    store_changes(abspath, old_contents, new_contents)


def find_and_write_commits():
    if git.has_changes():
        print("You have modified files!\n\n")
        print("Only run this script on a pristine tree.")
        sys.exit(1)
    for change_file in git.list_text_files():
        if len(change_file) == 0:
            continue
        try:
            abspath = os.path.abspath(change_file)
            editorconfig = get_properties(abspath)
            generate_changes(editorconfig, abspath, change_file)
        except EditorConfigError:
            print("Error occurred while getting EditorConfig properties")
    # Generate the commits:
    changes_sorted = Change.sort_by_date(changes_by_commit)
    changes_by_commit.clear() # save memory
    cr_files = {}
    for commit, gitinfo, change in changes_sorted:
        for change_file in change.files():
            line_numbers = change.line_numbers_for_file(change_file)
            editorconfig = get_properties(change_file)
            if editorconfig.get('end_of_line') == 'cr':
                # A converted CR next to a pending blank LF looks like CRLF.
                # Keep the original line boundaries across intermediate commits.
                if change_file not in cr_files:
                    old, new = replace_editorconfig(editorconfig, change_file)
                    cr_files[change_file] = (old.splitlines(True), new.splitlines(True))
                current, target = cr_files[change_file]
                for index in line_numbers:
                    current[index] = target[index]
                new_contents = b''.join(current)
            else:
                _, new_contents = replace_editorconfig(editorconfig, change_file,
                                                       line_numbers)
            with open(change_file, 'wb') as f:
                try:
                    f.write(new_contents)
                except IOError as e:
                    print("Error writing "+change_file)
                    raise e
        gitinfo.impersonate_and_write_commit(change.files())


if __name__ == "__main__":
    find_and_write_commits()
