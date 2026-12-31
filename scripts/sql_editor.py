"""Independently predict the SQL Editor text stored by MappingUtil.SqlEditorText."""
import re


_TOKEN = re.compile(r"""[ \t\r\n]+|--[^\r\n]*(?:\r\n?|\n|\Z)|/\*|[qQ]'[\s\S]|['"`\[]""")
_CLOSE = {"[": "]", "{": "}", "(": ")", "<": ">"}
_SPACE = re.compile(r" +|\r\n?|[\t\n]")


def editor_text(source):
    """Fold plain spaces first. An indented newline thus produces two spaces."""
    parts = []
    pos = 0
    while match := _TOKEN.search(source, pos):
        parts.append(source[pos:match.start()])
        token = match[0]
        pos = match.end()
        if token[0] in " \t\r\n":
            if pos < len(source):
                parts.append(_SPACE.sub(" ", token))
            continue
        if token.startswith("--"):
            parts.append(token)  # Includes the line terminator.
            continue
        if token == "/*":
            close = "*/"
        elif len(token) == 3:  # Oracle q'...' and nq'...'
            close = _CLOSE.get(token[2], token[2]) + "'"
        else:
            close = _CLOSE.get(token, token)
        # Adjacent quoted spans also cover doubled quote escapes.
        end = source.find(close, pos)
        while end >= 0 and close == "]" and source.startswith("]]", end):
            end = source.find(close, end + 2)
        pos = len(source) if end < 0 else end + len(close)
        parts.append(source[match.start():pos])
    parts.append(source[pos:])
    return "".join(parts)


def expected_text(api, source, result):
    """Older handlers ignore the request flag and return no format version."""
    if "sqlTextFormatVersion" not in result:
        return source
    version = result["sqlTextFormatVersion"]
    if type(version) is not int or version != 1:
        raise api.PSAPIError("未知的 SQL 格式版本，请核对保存结果，勿重复提交。")
    return editor_text(source)
