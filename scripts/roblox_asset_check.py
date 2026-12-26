#!/usr/bin/env python3
"""Heuristic inventory of Roblox asset IDs in Lua/Luau source.

Skips comments. No Roblox network access, full Luau parsing, moderation lookup, or permission check.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

SOURCE_SUFFIXES = {".lua", ".luau"}
SKIP_DIRS = {".git", ".svn", "node_modules", "target", "build", "dist"}
PROPERTY_NAMES = {
    "SoundId": "audio (SoundId)",
    "AnimationId": "animation (AnimationId)",
    "Image": "image (Image)",
    "Texture": "texture (Texture)",
    "TextureId": "texture (TextureId)",
    "TextureID": "texture (TextureID)",
    "ColorMap": "texture (ColorMap)",
    "MeshId": "mesh (MeshId)",
    "Video": "video (Video)",
    "AssetId": "generic asset (AssetId)",
    "Asset": "asset content (Asset)",
    "AudioContent": "audio content (AudioContent)",
}
# Names that are also common in plain config tables: a bare number is only a lead.
AMBIGUOUS_NAMES = {"AssetId", "Asset", "Image", "Texture", "Video"}

# Small lexer, enough to tell code, strings and comments apart. Not a parser.
TOKEN_RE = re.compile(
    r"""(?P<comment>--\[(?P<c>=*)\[.*?(?:\](?P=c)\]|\Z)|--[^\n]*)
    |(?P<long>\[(?P<l>=*)\[.*?(?:\](?P=l)\]|\Z))
    |(?P<string>"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*')
    |(?P<interp>`(?:\\.|[^`\\])*`)
    |(?P<number>0[xXbB][0-9A-Fa-f_]+|[0-9][0-9_]*(?:\.[0-9_]+)?(?:[eE][+-]?[0-9]+)?)
    |(?P<name>[A-Za-z_][A-Za-z0-9_]*)
    |(?P<op>\.\.=|\.\.\.|\.\.|==|~=|<=|>=|//|[^\s])""",
    re.DOTALL | re.VERBOSE,
)
TOKEN_KINDS = ("comment", "long", "string", "interp", "number", "name", "op")
URI_RE = re.compile(r"rbxassetid://([0-9]*)", re.IGNORECASE)
WEB_URI_RE = re.compile(r"https?://(?:www\.)?roblox\.com/asset/?\?id=([0-9]*)", re.IGNORECASE)
WEB_PAGE_RE = re.compile(
    r"\s*(?:https?://)?(?:www\.|create\.)?roblox\.com/(?:library|catalog|store|marketplace|dashboard)/", re.IGNORECASE
)
# Whole-string near misses: rbxasset://123, rbxassetid:/123, rbxassetid//123, rbxassetid123
TYPO_RE = re.compile(r"\s*rbxasset\w*?\s*:?\s*/*\s*[0-9]+\s*", re.IGNORECASE)
CODE_BREAKS = {",", ";", "{", "}"}
STATEMENT_WORDS = {"local", "return", "function", "end", "do"}

Token = Tuple[str, str, int]


def line_number_at(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def tokenize(text: str) -> List[Token]:
    """Return (kind, text, offset) for code tokens. Comments are dropped."""
    tokens: List[Token] = []
    for match in TOKEN_RE.finditer(text):
        kind = next(k for k in TOKEN_KINDS if match.group(k) is not None)
        if kind != "comment":
            tokens.append((kind, match.group(0), match.start()))
    return tokens


def string_body(token: Token) -> Tuple[str, int]:
    """Return the contents of a string token and the contents' file offset."""
    kind, raw, offset = token
    if kind == "long":
        opening = raw.index("[", 1) + 1
        closing = opening if raw.endswith("]") else 0
        return raw[opening:len(raw) - closing], offset + opening
    return raw[1:-1], offset + 1


def assigned_name(tokens: List[Token], equals: int) -> Tuple[Optional[str], bool]:
    """Name left of the '=' at index `equals`, and whether it is a member (x.Name / x["Name"])."""
    if equals >= 1 and tokens[equals - 1][0] == "name":
        return tokens[equals - 1][1], equals >= 2 and tokens[equals - 2][1] == "."
    if equals >= 3 and tokens[equals - 1][1] == "]" and tokens[equals - 2][0] == "string":
        member = equals >= 4 and tokens[equals - 4][1] not in CODE_BREAKS
        return string_body(tokens[equals - 2])[0], member
    return None, False


def property_for(tokens: List[Token], index: int) -> Optional[str]:
    """Asset property that the string at `index` appears to be assigned to."""
    for back in range(index - 1, max(-1, index - 25), -1):
        kind, value, _ = tokens[back]
        if value == "=" and kind == "op":
            name, _member = assigned_name(tokens, back)
            return name if name in PROPERTY_NAMES else None
        if (kind == "op" and value in CODE_BREAKS) or (kind == "name" and value in STATEMENT_WORDS):
            return None
    return None


def analyze_text(text: str, path: str = "<text>") -> Dict[str, List[Dict[str, object]]]:
    """Return references (literal IDs), warnings (likely mistakes) and unresolved (check by hand)."""
    references: List[Dict[str, object]] = []
    warnings: List[Dict[str, object]] = []
    unresolved: List[Dict[str, object]] = []
    tokens = tokenize(text)

    def note(bucket: List[Dict[str, object]], offset: int, code: str, message: str) -> None:
        bucket.append({"path": path, "line": line_number_at(text, offset), "code": code, "message": message})

    def add_reference(offset: int, asset_id: str, uri: str, prop: Optional[str]) -> None:
        references.append({
            "path": path,
            "line": line_number_at(text, offset),
            "asset_id": asset_id,
            "uri": uri,
            "usage": PROPERTY_NAMES[prop] if prop else "asset type not inferred",
        })
        if int(asset_id) == 0:
            note(warnings, offset, "zero-asset-id",
                 "Asset ID 0 is usually a placeholder, not a published asset ID; verify this reference.")

    def check_string(index: int) -> None:
        body, start = string_body(tokens[index])
        following = [t[1] for t in tokens[index + 1:index + 4]] + ["", "", ""]
        prop = property_for(tokens, index)
        matches = list(URI_RE.finditer(body)) + list(WEB_URI_RE.finditer(body))
        for match in matches:
            where, uri, asset_id, tail = start + match.start(), match.group(0), match.group(1), body[match.end():]
            looks_like_uri_only = not body[:match.start()].strip() and len(body.split()) <= 2
            if not tail and following[0] == "..":
                joined = following[1].strip("\"'")
                if re.fullmatch(r"[0-9]+", joined) and following[2] != "..":
                    add_reference(where, asset_id + joined, uri + joined, prop)
                else:
                    note(unresolved, where, "dynamic-id", "ID is joined on at runtime; print the final string to check it.")
            elif tail.startswith("%") or (tokens[index][0] == "interp" and tail.startswith("{")):
                note(unresolved, where, "dynamic-id", "ID is formatted in at runtime; print the final string to check it.")
            elif asset_id and not re.match(r"[\w{]", tail):
                add_reference(where, asset_id, uri, prop)
            elif not asset_id and not tail.strip():
                if prop:
                    note(warnings, where, "empty-asset-id", "Asset URI has no numeric ID; fill in a real asset ID.")
                else:
                    note(unresolved, where, "prefix-only",
                         "URI prefix with no ID: fine if code adds the ID later, broken if this is a placeholder.")
            elif looks_like_uri_only or prop:
                note(warnings, where, "malformed-asset-id",
                     "Text after the URI prefix is not a plain number: " + repr(body.strip()[:80]))
        if not matches and TYPO_RE.fullmatch(body):
            note(warnings, start, "malformed-asset-id",
                 "Looks like a mistyped rbxassetid://<digits> URI: " + repr(body.strip()[:80]))
        elif not matches and prop and WEB_PAGE_RE.match(body):
            note(warnings, start, "web-page-link", "This is a web page link, not an asset URI; use rbxassetid://<digits>.")

    def check_bare_number(index: int) -> None:
        """Handle `x.SoundId = 123` and `x.SoundId = "123"`; `index` is the '=' token."""
        name, member = assigned_name(tokens, index)
        if name not in PROPERTY_NAMES or index + 1 >= len(tokens):
            return
        value = tokens[index + 1]
        if value[0] not in ("string", "number"):
            return
        digits = string_body(value)[0].strip() if value[0] == "string" else value[1]
        after = tokens[index + 2][1] if index + 2 < len(tokens) else ""
        if not re.fullmatch(r"[0-9]+", digits) or after in {"..", "+", "-", "*", "/", "//", "%", "^", ":", "."}:
            return
        if not member or name in AMBIGUOUS_NAMES:
            note(unresolved, value[2], "bare-number",
                 name + " is a bare number here; check that code adds rbxassetid:// before it reaches an instance.")
        elif int(digits) == 0:
            note(warnings, value[2], "zero-asset-id", "Asset ID 0 is usually a placeholder; verify this reference.")
        else:
            note(warnings, value[2], "missing-rbxassetid-prefix",
                 name + " is given a bare number; the documented form is \"rbxassetid://<digits>\". "
                 "Ignore only if this is your own config table and code adds the prefix later.")

    for index, (kind, raw, _offset) in enumerate(tokens):
        if kind in ("string", "long", "interp"):
            check_string(index)
        elif kind == "op" and raw == "=":
            check_bare_number(index)

    return {"references": references, "warnings": warnings, "unresolved": unresolved}


def iter_source_files(paths: Sequence[Path]) -> Iterable[Path]:
    seen = set()
    for path in paths:
        if path.is_file():
            candidates = [path] if path.suffix.lower() in SOURCE_SUFFIXES else []
        elif path.is_dir():
            candidates = []
            for child in path.rglob("*"):
                if any(part in SKIP_DIRS or part.startswith(".") for part in child.relative_to(path).parts[:-1]):
                    continue
                if child.is_file() and child.suffix.lower() in SOURCE_SUFFIXES:
                    candidates.append(child)
        else:
            continue
        for candidate in sorted(candidates):
            resolved = candidate.resolve()
            if resolved not in seen:
                seen.add(resolved)
                yield candidate


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path, help="Lua/Luau file(s) or folder(s) to scan")
    parser.add_argument("--json", action="store_true", help="print machine-readable JSON")
    parser.add_argument("--fail-on-warning", action="store_true", help="exit 1 when any warning is found")
    args = parser.parse_args(argv)

    all_references: List[Dict[str, object]] = []
    all_warnings: List[Dict[str, object]] = []
    all_unresolved: List[Dict[str, object]] = []
    scan_errors: List[Dict[str, str]] = []
    files = list(iter_source_files(args.paths))
    for missing in (path for path in args.paths if not path.exists()):
        scan_errors.append({"path": str(missing), "message": "Path does not exist."})
    if not files:
        scan_errors.append({"message": "No .lua or .luau source files found in the supplied paths."})

    for file_path in files:
        try:
            text = file_path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError) as exc:
            scan_errors.append({"path": str(file_path), "message": "Could not read source: " + str(exc)})
            continue
        result = analyze_text(text, str(file_path))
        all_references.extend(result["references"])
        all_warnings.extend(result["warnings"])
        all_unresolved.extend(result["unresolved"])

    payload = {
        "files_scanned": len(files),
        "references": all_references,
        "warnings": all_warnings,
        "unresolved": all_unresolved,
        "errors": scan_errors,
        "scope": "Text scan only: does not validate Roblox IDs, availability, moderation, permissions, or runtime playback.",
    }
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print("Roblox asset reference scan (heuristic; no Roblox access)")
        print("Files scanned: {} | URI references: {} | warnings: {} | to check by hand: {}".format(
            len(files), len(all_references), len(all_warnings), len(all_unresolved)
        ))
        for ref in all_references:
            print("{}:{}  {}  [{}]".format(ref["path"], ref["line"], ref["uri"], ref["usage"]))
        for warning in all_warnings:
            print("WARN {}:{} [{}] {}".format(
                warning["path"], warning["line"], warning["code"], warning["message"]
            ))
        for item in all_unresolved:
            print("CHECK {}:{} [{}] {}".format(item["path"], item["line"], item["code"], item["message"]))
        for error in scan_errors:
            print("ERROR {}".format(error.get("path", "")) + (": " if error.get("path") else "") + error["message"])
        if not all_references and not all_warnings and not all_unresolved and not scan_errors:
            print("No detectable Roblox asset IDs found.")
        print("Note: IDs/status/permissions/runtime playback are not verified by this tool.")

    if scan_errors:
        return 2
    if args.fail_on_warning and all_warnings:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
