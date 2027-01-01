import os
import subprocess

import pytest

import editorconfig_git_preserve_history.git as git
from editorconfig_git_preserve_history.__main__ import find_and_write_commits, main


def run_git(*args):
    return subprocess.check_output(['git', *args])


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv('GIT_CONFIG_GLOBAL', os.devnull)
    monkeypatch.setenv('GIT_CONFIG_NOSYSTEM', '1')
    run_git('init', '-q')
    run_git('config', 'user.name', 'Tester')
    run_git('config', 'user.email', 'tester@example.org')
    return tmp_path


def commit_on_branch(repo, branch):
    # Point HEAD at the branch explicitly: the initial branch name from
    # `git init` depends on the user's git configuration.
    run_git('symbolic-ref', 'HEAD', 'refs/heads/' + branch)
    (repo / 'sample').write_bytes(b'hello\n')
    run_git('add', 'sample')
    run_git('commit', '-qm', 'First')
    return run_git('rev-parse', 'HEAD')


@pytest.mark.parametrize('branch', ['master', 'main'])
def test_current_branch(repo, branch):
    commit_on_branch(repo, branch)
    assert git.current_branch() == branch


def test_current_branch_unborn(repo):
    run_git('symbolic-ref', 'HEAD', 'refs/heads/master')
    assert git.current_branch() == 'master'


def test_current_branch_detached_head(repo):
    commit_on_branch(repo, 'feature')
    run_git('checkout', '-q', '--detach', 'HEAD')
    assert git.current_branch() is None


@pytest.mark.parametrize('branch', ['master', 'main'])
def test_refuses_to_run_on_main_branch(repo, branch, capsys):
    head = commit_on_branch(repo, branch)
    with pytest.raises(SystemExit) as exit_info:
        main([])
    assert exit_info.value.code == 1
    err = capsys.readouterr().err
    assert branch in err
    assert '--force-run-on-master' in err
    assert run_git('rev-parse', 'HEAD') == head


@pytest.mark.parametrize('flag', ['--force-run-on-main-branch',
                                  '--force-run-on-master'])
def test_force_flag_runs_on_master(repo, flag):
    head = commit_on_branch(repo, 'master')
    main([flag])
    # The sample file needs no reformatting, so no commits are written.
    assert run_git('rev-parse', 'HEAD') == head


def test_runs_on_feature_branch(repo):
    head = commit_on_branch(repo, 'feature')
    main([])
    assert run_git('rev-parse', 'HEAD') == head


def test_runs_on_detached_head(repo):
    head = commit_on_branch(repo, 'feature')
    run_git('checkout', '-q', '--detach', 'HEAD')
    main([])
    assert run_git('rev-parse', 'HEAD') == head


def test_force_flag_does_not_bypass_dirty_tree_check(repo):
    commit_on_branch(repo, 'master')
    (repo / 'sample').write_bytes(b'changed\n')
    with pytest.raises(SystemExit) as exit_info:
        main(['--force-run-on-master'])
    assert exit_info.value.code == 1


def test_find_and_write_commits_force_parameter(repo):
    head = commit_on_branch(repo, 'main')
    find_and_write_commits(force_run_on_main_branch=True)
    assert run_git('rev-parse', 'HEAD') == head


def test_force_flag_writes_reformatting_commits_on_master(repo):
    run_git('symbolic-ref', 'HEAD', 'refs/heads/master')
    (repo / '.editorconfig').write_text(
        'root = true\n[*]\ntrim_trailing_whitespace = true\n')
    (repo / 'sample').write_bytes(b'hello   \n')
    run_git('add', '.')
    run_git('commit', '-qm', 'First')
    head = run_git('rev-parse', 'HEAD')
    main(['--force-run-on-master'])
    assert run_git('rev-parse', 'HEAD') != head
    assert (repo / 'sample').read_bytes() == b'hello\n'


def test_refuses_on_unborn_main_branch(repo):
    run_git('symbolic-ref', 'HEAD', 'refs/heads/main')
    with pytest.raises(SystemExit) as exit_info:
        main([])
    assert exit_info.value.code == 1


def test_outside_repository_raises(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv('GIT_CONFIG_GLOBAL', os.devnull)
    monkeypatch.setenv('GIT_CONFIG_NOSYSTEM', '1')
    with pytest.raises(subprocess.CalledProcessError):
        main([])


def test_help(capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(['--help'])
    assert exit_info.value.code == 0
    assert '--force-run-on-master' in capsys.readouterr().out
