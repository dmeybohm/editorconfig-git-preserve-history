import os
import subprocess
import unittest

import pytest

import editorconfig_git_preserve_history.git as git

test_commit = """commit 9471e20cebc84f5931c77eb2bf6c8eb004ed2305
Author: A User <user@example.org>
Date:   Tue Feb 20 00:52:25 2018 -0500

    Move back to CRLF
    
    And test big message..
    Fix gitinfo.php
"""

commit_message = """Move back to CRLF

And test big message..
Fix gitinfo.php
"""


class GitTest(unittest.TestCase):
    def test_match_commit(self):
        commit = git.match_commit(test_commit)
        self.assertEqual("9471e20cebc84f5931c77eb2bf6c8eb004ed2305", commit)

    def test_match_author_at_beginning(self):
        author = git.match_author("Author: Cheese")
        self.assertEqual("Cheese", author)

    def test_match_author_after_something(self):
        author = git.match_author("SOmething\nAuthor: Cheese")
        self.assertEqual("Cheese", author)

    def test_match_author_in_middle(self):
        author = git.match_author(test_commit)
        self.assertEqual("A User <user@example.org>", author)

    def test_match_date(self):
        date = git.match_date(test_commit)
        self.assertEqual('Tue Feb 20 00:52:25 2018 -0500', date)

    def test_match_message(self):
        message = git.match_message(test_commit)
        self.assertEqual(commit_message, message)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv('GIT_CONFIG_GLOBAL', os.devnull)
    monkeypatch.setenv('GIT_CONFIG_NOSYSTEM', '1')
    run_git('init', '-q')
    run_git('config', 'user.name', 'Tester')
    run_git('config', 'user.email', 'tester@example.org')
    return tmp_path


def run_git(*args):
    return subprocess.check_output(['git', *args])


def commit_sample(repo, contents):
    (repo / 'sample').write_bytes(contents)
    run_git('add', 'sample')
    run_git('commit', '-qm', 'First')
    return run_git('rev-parse', 'HEAD')


def test_list_text_files_without_text_files(repo):
    assert git.list_text_files() == []


def test_failed_commit_raises(repo):
    commit_sample(repo, b'a \n')
    (repo / 'sample').write_bytes(b'a\n')
    info = git.GitCommitInfo('abc', 'matches no author', '2020-01-01T00:00:00Z', 'Message')
    with pytest.raises(subprocess.CalledProcessError):
        info.impersonate_and_write_commit(['sample'])


def test_commit_skipped_when_git_sees_no_change(repo):
    run_git('config', 'core.autocrlf', 'true')
    head = commit_sample(repo, b'a\r\n')
    (repo / 'sample').write_bytes(b'a\n')
    info = git.GitCommitInfo('abc', 'A User <user@example.org>', '2020-01-01T00:00:00Z', 'Message')
    info.impersonate_and_write_commit(['sample'])
    assert run_git('rev-parse', 'HEAD') == head


if __name__ == "__main__":
    unittest.main()
