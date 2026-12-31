import re
import tempfile
from typing import Dict, Tuple, AnyStr

from .util import get_contents_binary


# We don't do anything with encoding, because we just transform
# the ascii compatible parts. So I use latin1 here to not do any transformation:
FILE_ENCODING = 'latin1'


def replace_editorconfig(editorconfig: dict, file_path: str,
                         lines_to_change: Dict[int, bool] = {}) -> Tuple[bytes, bytes]:
    end_of_line = editorconfig.get('end_of_line', '')
    trim_trailing_whitespace = editorconfig.get('trim_trailing_whitespace') in (True, 'true')
    insert_final_newline = editorconfig.get('insert_final_newline') in (True, 'true')

    indent_style = None
    if 'indent_style' in editorconfig:
        indent_style = editorconfig['indent_style']
    eol = {'lf': '\n', 'crlf': '\r\n', 'cr': '\r'}.get(end_of_line)

    old_contents = get_contents_binary(file_path)
    lines = old_contents.splitlines(keepends=True)
    with tempfile.TemporaryFile(mode='w+b') as tmp:
        last_line = len(lines) - 1
        for line_number, orig_line in enumerate(lines):
            text = orig_line.decode(FILE_ENCODING)
            modified_line = text.rstrip('\r\n')
            ending = text[len(modified_line):]
            if trim_trailing_whitespace and (ending or insert_final_newline):
                modified_line = modified_line.rstrip(' \t')

            # Handle spaces vs tabs:
            if indent_style == 'tab':
                modified_line = expand_to_tabs(editorconfig, modified_line)
            elif indent_style == 'space':
                modified_line = expand_to_spaces(editorconfig, modified_line)

            if ending or (line_number == last_line and insert_final_newline):
                modified_line += eol or ending or '\n'

            # Write either the modified line or the original line:
            if not lines_to_change or line_number in lines_to_change:
                tmp.write(modified_line.encode(FILE_ENCODING))
            else:
                tmp.write(orig_line)

        tmp.seek(0, 0)
        new_contents = tmp.read()  # type: bytes
        return old_contents, new_contents


def expand_to_spaces(editorconfig: dict, modified_line: str) -> str:
    indent_size, tab_size = get_indent_sizes(editorconfig)
    return replace_leading_tabs_with_spaces(modified_line, indent_size)


def expand_to_tabs(editorconfig: dict, modified_line: str) -> str:
    indent_size, tab_size = get_indent_sizes(editorconfig)
    return replace_leading_spaces_with_tabs(modified_line, indent_size, tab_size)


def get_indent_sizes(editorconfig: dict) -> Tuple[int, int]:
    indent_size = get_indent_size(editorconfig)
    tab_size = get_tab_size(editorconfig)
    return indent_size, tab_size


def get_tab_size(editorconfig: dict, no_recurse: bool = False) -> int:
    if 'tab_width' in editorconfig:
        tab_size = int(editorconfig['tab_width'])
    else:
        if no_recurse:
            tab_size = 4
        else:
            tab_size = get_indent_size(editorconfig)
    return tab_size


def get_indent_size(editorconfig: dict) -> int:
    indent_size = 4
    if 'indent_size' in editorconfig:
        indent_size = editorconfig['indent_size']
        if indent_size == 'tab':
            indent_size = get_tab_size(editorconfig, no_recurse=True)
        else:
            indent_size = int(indent_size)
    return indent_size


def replace_leading_tabs_with_spaces(line: str, indent_size: int) -> str:
    # Count leading whitespace and convert it all to spaces:
    match = re.match(r'^([ \t]+)', line)
    if match is None:
        return line
    leading_whitespace = match.group(1)
    line = line[len(leading_whitespace):]
    leading_whitespace = leading_whitespace.replace('\t', ' ' * indent_size)
    return leading_whitespace + line


def replace_leading_spaces_with_tabs(line: str, indent_size: int,
                                     tab_size: int) -> str:
    # Count leading whitespace and convert it all to spaces:
    match = re.match(r'^([ \t]+)', line)
    if match is None:
        return line
    leading_whitespace = match.group(1)
    line = line[len(leading_whitespace):]
    # Convert all leading spaces that will match into tabs:
    leading_whitespace = replace_leading_tabs_with_spaces(leading_whitespace,
                                                          tab_size)
    total_len = len(leading_whitespace)
    num_tabs = int(total_len / indent_size)
    num_spaces = int(total_len % indent_size)
    tabs_str = '\t' * num_tabs
    return tabs_str + (' ' * num_spaces) + line
