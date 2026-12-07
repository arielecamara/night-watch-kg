"""Refuse personal names, emails, locations or machine paths in tracked files."""
from __future__ import annotations

import hashlib
import re
import subprocess
from pathlib import Path

from night_watch_kg.config import REPO_ROOT

# Patterns are built at runtime so this file does not store a forbidden literal path.
PATH_PATTERNS = (
    re.compile("C:" + re.escape("\\Users\\"), re.I),
    re.compile("C:" + re.escape("/Users/"), re.I),
    re.compile("/Users/" + r"[A-Za-z]"),
    re.compile("Down" + "loads" + re.escape("\\")),
    re.compile("/" + "Down" + "loads" + "/"),
)
# Generic tokens that are not personal in themselves.
LITERALS = (
    "gmail" + ".com",
)
# Personal name, place, machine and email tokens are stored only as (length, SHA-256 of the
# lower-cased token), so this file does not contain them. Every window of that length in the
# lower-cased text is hashed and compared (case-insensitive substring match).
HASHED_TOKENS = (
    (6, "4ee2eb1186d79b31196430a35f9d3523c6cd7e082958cda838ee0a12ae7e3046"),
    (7, "33330d7f7a56262d9ba7bcf833ded1ec7c5fff4af12d8170819a794e975b9f26"),
    (15, "3fa845da7d4b07912ff4b9a15f90782d33dcee0c29bec2ccf32a0fe055e2085f"),
    (12, "30abfeb5a7f30c0177de7d56d53ee2f5eb3077211b8c92e94650cb637b46b8ba"),
    (6, "17e922c7e943059789ff0e2118e6d63a58b41dedd459e85ffc684d834df0f88f"),
    (13, "a7c2e0b6af62c64c995659752b2239a622d6b25626ffdd92bac1622452955bd8"),
    (13, "17ea1c44618817c156042a6bc14e2a34779f6f502574dd2da708c771d1ee3542"),
)
# Exact strings that are allowed even though they contain a hashed token: the public repository
# URL and the image name. Stored only as (length, SHA-256 of the exact string). An occurrence is
# masked before scanning only when it stands alone: not preceded by [A-Za-z0-9.-], and followed by
# the end of the text, a delimiter, or ".git" plus a delimiter. Anything else is still scanned.
ALLOWED_EXACT = (
    (38, "39f9f95febdcda1fd12c37cdfcdd93c2b77b42f172b3d2aaaa37905427a15a19"),
    (35, "68cd0da203b50c56bcd69f01febf12794d3884f9a8a481c76913b636a375b4b7"),
)
_ALLOWED_BEFORE_BAD = re.compile(r"[A-Za-z0-9.\-]")
_ALLOWED_AFTER = re.compile(r"(?:\.git)?(?=$|[\s/:)\]`'\"<>#?,;])")
SKIP_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".pdf", ".pyc", ".parquet"}


def _has_hashed_token(text: str) -> bool:
    low = text.lower()
    for length in {n for n, _ in HASHED_TOKENS}:
        digests = {d for n, d in HASHED_TOKENS if n == length}
        for i in range(len(low) - length + 1):
            if hashlib.sha256(low[i:i + length].encode("utf-8")).hexdigest() in digests:
                return True
    return False


def _mask_allowed(text: str) -> str:
    chars = list(text)
    for length, digest in ALLOWED_EXACT:
        for i in range(len(text) - length + 1):
            if hashlib.sha256(text[i:i + length].encode("utf-8")).hexdigest() != digest:
                continue
            if i > 0 and _ALLOWED_BEFORE_BAD.match(text[i - 1]):
                continue
            if not _ALLOWED_AFTER.match(text, i + length):
                continue
            chars[i:i + length] = " " * length
    return "".join(chars)


def test_hashed_tokens_are_well_formed():
    assert HASHED_TOKENS
    assert all(n > 0 and len(d) == 64 for n, d in HASHED_TOKENS)
    assert all(n > 0 and len(d) == 64 for n, d in ALLOWED_EXACT)


def test_tracked_files_have_no_personal_data():
    out = subprocess.check_output(["git", "ls-files", "-z"], cwd=REPO_ROOT)
    paths = [Path(p) for p in out.decode("utf-8").split("\0") if p]
    assert paths, "git ls-files returned nothing"
    hits = []
    for rel in paths:
        path = REPO_ROOT / rel
        if path.suffix.lower() in SKIP_SUFFIXES or not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        text = _mask_allowed(text)
        for pat in PATH_PATTERNS:
            if pat.search(text):
                hits.append(rel.as_posix() + " (path)")
                break
        else:
            if any(token in text for token in LITERALS) or _has_hashed_token(text):
                hits.append(rel.as_posix() + " (literal)")
    assert not hits, "personal data in tracked files: " + "; ".join(hits)
