"""`sdlc-tools provenance`: the plugin version and bindings hash, as one HTML comment.

A pull request body or a friction issue ends with this line, so a metric can
group its subject by the `apptension-sdlc` release and the repo's bindings
that produced it.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from . import jsontext
from .bindings import read_bindings, repo_root
from .cliargs import parse

PLUGIN = "apptension-sdlc"
UNKNOWN = "unknown"
NONE = "none"
HASH_LENGTH = 12
# Each provider's manifest, relative to the plugin root. The first one whose
# `name` is this plugin gives the version.
MANIFESTS = (
    ".claude-plugin/plugin.json",
    ".codex-plugin/plugin.json",
    ".cursor-plugin/plugin.json",
    "plugin.json",
)


def _manifest_version(path: Path) -> str | None:
    try:
        data = jsontext.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("name") != PLUGIN:
        return None
    version = data.get("version")
    return version if isinstance(version, str) and version else None


def plugin_version(start: Path) -> str:
    """The version in the nearest `apptension-sdlc` manifest at or above `start`.

    A skill directory injected without its plugin has no manifest above it,
    which gives `unknown`.
    """
    for directory in (start, *start.parents):
        for manifest in MANIFESTS:
            version = _manifest_version(directory / manifest)
            if version is not None:
                return version
    return UNKNOWN


def bindings_hash(repo: Path) -> str:
    """The first 12 hex characters of SHA-256 over the bindings rows.

    The rows are hashed as JSON with sorted keys, so column alignment and
    row order leave the hash unchanged and any label or value changes it.
    A repo with no Dev flow bindings section gives `none`.
    """
    bindings = read_bindings(repo)
    if not bindings.found:
        return NONE
    canonical = json.dumps(bindings.rows, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:HASH_LENGTH]


def marker(version: str, digest: str) -> str:
    return f"<!-- {PLUGIN}:version={version} bindings={digest} -->"


HELP = """\
Usage:
  sdlc-tools provenance [<repo>]

Print the provenance marker a pull request body or a friction issue ends
with:

  <!-- apptension-sdlc:version=<version> bindings=<hash> -->

  version  `version` in the nearest apptension-sdlc manifest above this
           tool (.claude-plugin/, .codex-plugin/ or .cursor-plugin/
           plugin.json, or a root plugin.json). `unknown` when the skill
           directory runs without its plugin.
  hash     the first 12 hex characters of SHA-256 over the Dev flow
           bindings rows, as JSON with sorted keys. Column alignment and
           row order do not change it. `none` when the repo has no
           bindings section.

Arguments:
  <repo>  A path inside the repository. Default: the current directory.
          The bindings are found as `sdlc-tools bindings` finds them.

Output:
  One text line on stdout: the marker.

Exit codes:
  0  Printed. An unknown version or absent bindings is part of the line.
  1  Not used: this command makes no gh or git call.
  2  Wrong call: an unknown option, or more than one <repo>.

Example:
  uv run --project "$T" sdlc-tools provenance .
  $T is the tools/sdlc-tools directory beside the calling skill's SKILL.md.
"""


def run(args: list[str]) -> int:
    parsed = parse("provenance", args, optional=("repo",))
    start = Path(parsed.positionals[0]).resolve() if parsed.positionals else Path.cwd()
    version = plugin_version(Path(__file__).resolve().parent)
    print(marker(version, bindings_hash(repo_root(start))))
    return 0
