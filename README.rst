editorconfig-git-preserve-history
=================================

This tool is a script that runs on a git repository that contains `editorconfig`_ files.
This rewrites all the text files in the repository to update the whitespace in accordance with
the editorconfig, but preserves history by writing new commits with the original authorship and
commit date.

The purpose of this is twofold: to maintain the original authorship of changes as reported
by git blame, thus making the original authorship information more accessible even
when using editorconfig, and also to avoid the hassle of having to handle large
numbers of changes due to files that are drastically different from what's
configured in an .editorconfig.

By rewriting all the whitespace at once with this tool, you can keep your
editorconfig plugin in your editor enabled, avoid unnecessary whitespace changes
in other, more important code changes, and at the same time preserve the usefulness
of git blame on files that have drastically different whitespace from your editorconfig
files.

Installation
------------

Python 3.11 or later is required. On macOS, you can install `homebrew` first and then:

.. code:: sh

    brew install python3

With pip
--------

After installing Python 3

.. code:: sh

    pip3 install EditorConfigGitPreserveHistory



Running
-------

.. code:: sh

    editorconfig-git-preserve-history

Run it on a separate branch, so the reformatting commits can be reviewed as a
pull request. The script refuses to run on the ``master`` or ``main`` branch;
pass ``--force-run-on-main-branch`` (alias ``--force-run-on-master``) to run
there anyway.

The script will write commits into your current branch that reformat according
to the `.editorconfig` that applies to each file in your repository. It will
also add "Impersonator:" and "Original-Commit:" lines to the commit message of each
commit to reference back to the previous commit and inform whoever looks at the
log who created this whitespace commit. It looks like this:

.. code::

    commit 0e5f0feb7f9453b2fc8595f3db7835dbfe57db0e
    Author: Original Author <originalauthor@example.com>
    Date:   Mon Feb 19 20:33:06 2018 -0500

    Add editorconfig module to requirements.txt
    
    Original-Commit: 0e9d1d4bd3fe4cb278ed785bdb229e519eccc857
    Impersonator: New Author <newauthor@example.com>

You can then put those commits up on github and issue a pull request to change all the whitespace in
your project, but preserve the original authorship.

This way, if you do `git blame` you will still see the original author
of each line, but the whitespace will also be updated.

Git counts lines by LF. With ``end_of_line = cr``, Git sees the entire
converted file as one line, so ``git blame`` shows a single author for it.
To inspect individual line authors, run ``git blame <revision> -- <path>``
at the revision before conversion while the file still has LF or CRLF endings.

Alternative: .git-blame-ignore-revs
-----------------------------------

Since version 2.23, Git can skip chosen commits when it assigns blame. If you
reformat the whole repository in one ordinary commit, you can list the full
hash of that commit in a ``.git-blame-ignore-revs`` file at the root of the
repository:

.. code::

    # Reformat according to .editorconfig
    1234567890abcdef1234567890abcdef12345678

Then tell ``git blame`` to read the file:

.. code:: sh

    git config blame.ignoreRevsFile .git-blame-ignore-revs

GitHub's blame view reads a file with that name automatically. On the command
line, every clone has to set the option itself, and tools that don't read the
file show the reformatting commit as the author of each reformatted line.

Consider that approach first, because it keeps the reformatting in one commit
that carries your own name. Use this tool when ``git blame`` should show the
original authors everywhere without any configuration, and you accept one
extra commit for each original commit whose lines are reformatted.

Developing
----------

Create a virtual environment with the venv module:

.. code:: sh

    python3 -m venv venv

Then activate the environment and install the requirements from the `requirements.txt` file:

.. code:: sh

    . venv/bin/activate
    pip install -r requirements.txt

Run the tests with pytest before issuing a PR:

.. code:: sh

    python -m pytest

You can also run `mypy`, the Python static analyzer, to check for typing errors:

.. code:: sh

    mypy --ignore-missing-imports -p editorconfig_git_preserve_history

.. _editorconfig: http://editorconfig.org
