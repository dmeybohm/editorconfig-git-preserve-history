#!/usr/bin/env python3
import argparse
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
    if store_changes(abspath, old_lines, new_lines) is LineBoundaries.MAY_SHIFT:
        return old_lines, new_lines
    return None


# The reformatting commits are meant to be reviewed as a pull request from a
# separate branch, so refuse to write them directly onto the main branch.
MAIN_BRANCHES = ('master', 'main')


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog='editorconfig-git-preserve-history',
        description='Reformat the files in this repository according to '
                    '.editorconfig, writing one commit per original commit '
                    'so that git blame keeps the original authorship.')
    parser.add_argument(
        '--force-run-on-main-branch', '--force-run-on-master',
        action='store_true',
        help='run even on the master/main branch; this only bypasses the '
             'branch check, the working tree must still be pristine')
    return parser.parse_args(argv)


def find_and_write_commits(force_run_on_main_branch: bool = False):
    branch = git.current_branch()
    if branch in MAIN_BRANCHES and not force_run_on_main_branch:
        print("Refusing to run on the '{}' branch.".format(branch),
              file=sys.stderr)
        print("Create a separate branch for the reformatting commits and "
              "run there, or pass --force-run-on-main-branch "
              "(alias --force-run-on-master) to run on '{}' anyway."
              .format(branch), file=sys.stderr)
        sys.exit(1)
    if git.has_changes():
        print("You have modified files!\n\n")
        print("Only run this script on a pristine tree.")
        sys.exit(1)
    file_lines = {}
    for change_file in git.list_text_files():
        if len(change_file) == 0:
            continue
        try:
            abspath = os.path.abspath(change_file)
            editorconfig = get_properties(abspath)
            lines = generate_changes(editorconfig, abspath, change_file)
            if lines is not None:
                file_lines[abspath] = lines
        except EditorConfigError:
            print("Error occurred while getting EditorConfig properties")
    # Generate the commits:
    changes_sorted = Change.sort_by_date(changes_by_commit)
    changes_by_commit.clear() # save memory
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
                current = format_lines(get_properties(change_file), source, line_numbers)
            with open(change_file, 'wb') as f:
                try:
                    f.writelines(current)
                except IOError as e:
                    print("Error writing "+change_file)
                    raise e
        gitinfo.impersonate_and_write_commit(change.files())


def main(argv: list[str] | None = None):
    args = parse_args(argv)
    find_and_write_commits(
        force_run_on_main_branch=args.force_run_on_main_branch)


if __name__ == "__main__":
    main()
