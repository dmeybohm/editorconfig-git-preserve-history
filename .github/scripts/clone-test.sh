#!/bin/sh

set -eu

test_dir=$(mktemp -d)
trap 'rm -rf "$test_dir"' EXIT
git clone --quiet --no-hardlinks . "$test_dir/clonetest"
cd "$test_dir"

cat > .editorconfig << EOF
# editorconfig.org
root = true

[*]
indent_style = tab
indent_size = 4
end_of_line = lf
charset = utf-8
trim_trailing_whitespace = true
insert_final_newline = true
EOF

cd clonetest 
original_commit=153c40eae86411b674e95235b4a66c8b4ee16024
git checkout --quiet --detach "$original_commit"
git config user.name 'CI'
git config user.email 'ci@example.org'
editorconfig-git-preserve-history
test "$(git rev-parse HEAD)" != "$original_commit"
test -z "$(git status --porcelain)"
