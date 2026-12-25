"""Reads JSON with comments, for the other tests."""
import collections, json, re

NOTE = re.compile(r'"(?:[^"\\]|\\.)*"|//[^\n]*|/\*.*?\*/', re.S)


def comments(text):
    """Every line of a comment."""
    found = collections.Counter()
    for m in NOTE.finditer(text.replace("\r", "")):
        if m[0][0] == "/":
            # two on one line are printed as one
            for line in re.split(r"\n|//|/\*|\*/|#", m[0]):
                found.update(["".join(line.split()).strip("*/#")] if line.strip(" \t*/#") else [])
    return found


def plain(text):
    """Without comments and without commas at the end."""
    text = NOTE.sub(lambda m: m[0] if m[0][0] == '"' else " ", text.lstrip("\ufeff"))
    return re.sub(r'("(?:[^"\\]|\\.)*")|,(\s*[\]}])', lambda m: m[1] or m[2], text)


def data(text):
    """All documents, objects as lists of pairs."""
    text, at, found = plain(text), 0, []
    decoder = json.JSONDecoder(object_pairs_hook=lambda pairs: ("object", pairs), parse_int=float)
    while True:
        at = re.compile(r"\s*").match(text, at).end()
        if at == len(text):
            return found
        value, at = decoder.raw_decode(text, at)
        found.append(value)
