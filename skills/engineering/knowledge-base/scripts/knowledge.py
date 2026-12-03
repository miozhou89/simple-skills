#!/usr/bin/env python3
"""Knowledge bundle format v0.2 toolkit: create, validate, and consume knowledge bundles.

A bundle is a directory of markdown files with YAML frontmatter. This script is
the deterministic part of the `knowledge-base` skill: it never calls an LLM and never
invents content. It only reads, validates, indexes, and queries what is on disk.

Requires Python 3.9+ and PyYAML (`pip install pyyaml`).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import unquote

try:
    import yaml
except ImportError:  # pragma: no cover - exercised only on a bad install
    sys.stderr.write(
        "knowledge.py requires PyYAML. Install it with: python3 -m pip install pyyaml\n"
    )
    raise SystemExit(2)


FORMAT_VERSION = "0.2"
RESERVED_FILENAMES = {"index.md", "log.md"}
STATUS_VALUES = {"draft", "stable", "deprecated"}
TRUST_TIERS = {"unverified", "machine-confirmed", "human-reviewed"}
PROJECT_BUNDLE_REL = Path("docs") / "knowledge"
GLOBAL_BUNDLE_REL = Path(".agents") / "knowledge"
BUNDLE_HELP = "bundle directory; use '-' for the project/global default"

_ACTOR_RE = re.compile(
    r"^(?:human:\S+|process:\S+|[A-Za-z0-9_.@-]+(?:/[A-Za-z0-9_.@+-]+)+)$"
)
_SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
_LINK_RE = re.compile(
    r"(?<!!)\[[^\]]*\]\(\s*(<[^>]+>|[^)\s]+)(?:\s+[\"'][^\"']*[\"'])?\s*\)"
)
_FOOTNOTE_USE_RE = re.compile(r"\[\^([^\]]+)\]")
_FOOTNOTE_DEF_RE = re.compile(r"^\[\^([^\]]+)\]:", re.M)
_FILE_EXT_RE = re.compile(
    r"\.(?:md|sql|py|json|ya?ml|txt|csv|ts|js|toml|sh|ipynb|lookml)$", re.I
)


class KnowledgeError(Exception):
    """A problem that makes a requested operation impossible."""


# ---------------------------------------------------------------------------
# YAML: keep timestamps as the author wrote them (string), not datetime objects.
# ---------------------------------------------------------------------------


class _Loader(yaml.SafeLoader):
    pass


_Loader.yaml_implicit_resolvers = {
    ch: [
        (tag, regexp)
        for tag, regexp in resolvers
        if tag != "tag:yaml.org,2002:timestamp"
    ]
    for ch, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
}


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


def parse_timestamp(value: Any) -> datetime | None:
    """Parse a format timestamp: ISO 8601 with an explicit UTC offset.

    Date-only values and values without a timezone return None. The format requires
    the offset because a date-only instant is different in every timezone.
    """
    if not isinstance(value, str) or "T" not in value:
        return None
    raw = value.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed


def parse_now(value: str | None) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)
    raw = value.strip()
    if "T" not in raw:
        try:
            return datetime.fromisoformat(raw).replace(tzinfo=timezone.utc)
        except ValueError as exc:
            raise KnowledgeError(f"--now is not an ISO date/datetime: {value!r}") from exc
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError as exc:
        raise KnowledgeError(f"--now is not an ISO datetime: {value!r}") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def one_line(text: Any) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def rel_posix(path: Path, bundle: Path) -> str:
    return path.relative_to(bundle).as_posix()


def concept_id_from_rel(rel: str) -> str:
    return rel[:-3] if rel.endswith(".md") else rel


def is_hidden_rel(rel: Path) -> bool:
    return any(part.startswith(".") for part in rel.parts)


def iter_markdown(bundle: Path) -> Iterable[Path]:
    for path in sorted(bundle.rglob("*.md")):
        rel = path.relative_to(bundle)
        if is_hidden_rel(rel) or not path.is_file():
            continue
        yield path


def strip_fenced(markdown_text: str) -> str:
    """Drop fenced code blocks so link detection ignores examples."""
    out: list[str] = []
    fence: str | None = None
    for line in markdown_text.splitlines():
        match = re.match(r"^\s*(`{3,}|~{3,})", line)
        if match:
            marker = match.group(1)
            if fence is None:
                fence = marker[0]
                out.append("")
                continue
            if marker[0] == fence:
                fence = None
                out.append("")
                continue
        out.append("" if fence is not None else line)
    return "\n".join(out)


def extract_links(markdown_text: str) -> list[str]:
    text = strip_fenced(markdown_text)
    return [match.group(1) for match in _LINK_RE.finditer(text)]


def resolve_link(bundle: Path, doc_path: Path, target: str) -> tuple[str | None, Path | None]:
    """Resolve a markdown link target.

    Returns (status, resolved_path):
      status is None for external/anchor links, "ok" when the target exists,
      "broken" when it does not, and "outside" when it escapes the bundle.
    """
    target = target.strip()
    if target.startswith("<") and target.endswith(">"):
        target = target[1:-1]
    if not target or target.startswith("#") or target.startswith("//"):
        return None, None
    if _SCHEME_RE.match(target):
        return None, None
    target = unquote(target).split("#", 1)[0].split("?", 1)[0]
    if not target:
        return None, None
    candidate = (
        bundle / target.lstrip("/")
        if target.startswith("/")
        else doc_path.parent / target
    )
    try:
        resolved_rel = candidate.resolve().relative_to(bundle.resolve())
    except ValueError:
        return "outside", candidate
    if candidate.exists():
        return "ok", resolved_rel
    return "broken", resolved_rel


def path_like(value: str) -> bool:
    """Whether a path-valued field should be checked for existence."""
    value = value.strip()
    if not value:
        return False
    if value.startswith(("/", "./", "../")):
        return True
    if _SCHEME_RE.match(value):
        return False
    return bool(_FILE_EXT_RE.search(value))


def resolve_field_candidates(
    bundle: Path, doc_path: Path, value: str
) -> list[Path]:
    raw = unquote(value.strip()).split("#", 1)[0].split("?", 1)[0]
    if raw.startswith("/"):
        return [bundle / raw.lstrip("/")]
    # Sample bundles use bundle-root-relative values; specs also allow doc-relative.
    return [bundle / raw, doc_path.parent / raw]


def normalize_verified(frontmatter: dict[str, Any]) -> list[dict[str, Any]]:
    raw = frontmatter.get("verified")
    if raw is None:
        return []
    if isinstance(raw, dict):
        return [raw]
    if isinstance(raw, list):
        return [entry for entry in raw if isinstance(entry, dict)]
    return []


def trust_tier(frontmatter: dict[str, Any]) -> str:
    events = normalize_verified(frontmatter)
    if not events:
        return "unverified"
    if any(str(event.get("by") or "").startswith("human:") for event in events):
        return "human-reviewed"
    return "machine-confirmed"


def is_stale(frontmatter: dict[str, Any], now: datetime) -> bool:
    stale_after = parse_timestamp(frontmatter.get("stale_after"))
    if stale_after is None:
        return False
    return now >= stale_after


def dump_frontmatter(frontmatter: dict[str, Any]) -> str:
    text = yaml.safe_dump(
        frontmatter, sort_keys=False, allow_unicode=True, default_flow_style=False
    ).rstrip()
    return f"---\n{text}\n---\n\n"


def slug_title(stem: str) -> str:
    return re.sub(r"[-_]+", " ", stem).strip() or stem


def _find_repo_root(start: Path) -> Path | None:
    current = start.resolve()
    if current.is_file():
        current = current.parent
    for candidate in (current, *current.parents):
        if (candidate / ".git").exists():
            return candidate
    return None


def default_bundle_paths(start: Path) -> tuple[Path | None, Path, Path | None]:
    """Return (project_path, global_path, repo_root).

    Project bundles live at <repo>/docs/knowledge; global bundles at
    ~/.agents/knowledge. The project path is None outside a git repository.
    """
    repo = _find_repo_root(start)
    project = repo / PROJECT_BUNDLE_REL if repo is not None else None
    global_path = Path.home() / GLOBAL_BUNDLE_REL
    return project, global_path, repo


def existing_default_bundle(start: Path) -> tuple[str, Path] | None:
    """First existing default bundle: project, then global. Never merges."""
    project, global_path, _ = default_bundle_paths(start)
    seen: set[Path] = set()
    for scope, path in (("project", project), ("global", global_path)):
        if path is None:
            continue
        resolved = path.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        if path.is_dir():
            return scope, path
    return None


def write_default_bundle(start: Path) -> tuple[str, Path]:
    """Project inside a git repo, global outside. Used by `init` and `where`."""
    project, global_path, _ = default_bundle_paths(start)
    if project is not None:
        return "project", project
    return "global", global_path


def _is_default_bundle_arg(value: Any) -> bool:
    return value is None or str(value).strip() == "-"


def resolve_cli_bundle(
    value: Any, *, allow_missing: bool = False, start: Path | None = None
) -> Path:
    """Resolve an explicit BUNDLE, or '-'/None via project-then-global lookup."""
    if not _is_default_bundle_arg(value):
        return Path(value).resolve()
    base = start or Path.cwd()
    existing = existing_default_bundle(base)
    if existing is not None:
        return existing[1].resolve()
    if allow_missing:
        return write_default_bundle(base)[1].resolve()
    project, global_path, _ = default_bundle_paths(base)
    looked = ", ".join(
        str(path) for path in (project, global_path) if path is not None
    )
    raise KnowledgeError(
        f"no knowledge bundle found in default paths: {looked}. "
        "Run `init` to create one, or pass an explicit BUNDLE."
    )


# ---------------------------------------------------------------------------
# Documents and concepts
# ---------------------------------------------------------------------------


@dataclass
class Document:
    path: Path
    rel: str
    frontmatter: dict[str, Any]
    body: str
    has_frontmatter: bool


def parse_document(path: Path, bundle: Path) -> Document:
    rel = rel_posix(path, bundle)
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as exc:
        raise KnowledgeError(f"{rel}: not valid UTF-8 ({exc})") from exc
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return Document(path, rel, {}, text, False)
    end = next(
        (i for i in range(1, len(lines)) if lines[i].strip() == "---"), None
    )
    if end is None:
        raise KnowledgeError(f"{rel}: unterminated YAML frontmatter block")
    try:
        frontmatter = yaml.load("\n".join(lines[1:end]), Loader=_Loader) or {}
    except yaml.YAMLError as exc:
        raise KnowledgeError(f"{rel}: invalid YAML frontmatter: {exc}") from exc
    if not isinstance(frontmatter, dict):
        raise KnowledgeError(f"{rel}: frontmatter must be a YAML mapping")
    body_lines = lines[end + 1 :]
    if body_lines and body_lines[0] == "":
        body_lines = body_lines[1:]
    return Document(path, rel, frontmatter, "\n".join(body_lines), True)


@dataclass
class Concept:
    path: Path
    rel: str
    frontmatter: dict[str, Any]
    body: str

    @property
    def id(self) -> str:
        return concept_id_from_rel(self.rel)

    @property
    def type(self) -> str:
        value = self.frontmatter.get("type")
        return value.strip() if isinstance(value, str) else ""

    @property
    def title(self) -> str:
        value = self.frontmatter.get("title")
        return value.strip() if isinstance(value, str) and value.strip() else self.path.stem

    @property
    def description(self) -> str:
        value = self.frontmatter.get("description")
        return one_line(value) if isinstance(value, str) else ""

    @property
    def tags(self) -> list[str]:
        raw = self.frontmatter.get("tags")
        if isinstance(raw, list):
            return [str(tag).strip() for tag in raw if str(tag).strip()]
        if isinstance(raw, str):
            return [tag.strip() for tag in raw.split(",") if tag.strip()]
        return []

    @property
    def status(self) -> str:
        value = self.frontmatter.get("status")
        return value if isinstance(value, str) and value else "stable"

    @property
    def generated_at(self) -> str | None:
        generated = self.frontmatter.get("generated")
        if isinstance(generated, dict) and isinstance(generated.get("at"), str):
            return generated["at"]
        return None

    def summary(self, now: datetime) -> dict[str, Any]:
        return {
            "id": self.id,
            "path": self.rel,
            "type": self.type,
            "title": self.title,
            "description": self.description,
            "tags": self.tags,
            "status": self.status,
            "trust": trust_tier(self.frontmatter),
            "stale": is_stale(self.frontmatter, now),
            "generated_at": self.generated_at,
            "runtime": self.frontmatter.get("runtime"),
        }


def load_concepts(
    bundle: Path, now: datetime
) -> tuple[list[Concept], list[dict[str, str]]]:
    bundle = bundle.resolve()
    if not bundle.is_dir():
        raise KnowledgeError(f"bundle directory not found: {bundle}")
    concepts: list[Concept] = []
    skipped: list[dict[str, str]] = []
    for path in iter_markdown(bundle):
        if path.name in RESERVED_FILENAMES:
            continue
        try:
            doc = parse_document(path, bundle)
        except KnowledgeError as exc:
            skipped.append({"path": rel_posix(path, bundle), "error": str(exc)})
            continue
        if not doc.has_frontmatter:
            skipped.append(
                {
                    "path": doc.rel,
                    "error": "missing YAML frontmatter (not a concept)",
                }
            )
            continue
        concepts.append(Concept(path, doc.rel, doc.frontmatter, doc.body))
    return concepts, skipped


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


@dataclass
class Finding:
    path: str
    level: str
    code: str
    message: str


@dataclass
class Report:
    bundle: Path
    now: datetime
    findings: list[Finding] = field(default_factory=list)
    concepts: list[Concept] = field(default_factory=list)

    def add(self, path: str, level: str, code: str, message: str) -> None:
        self.findings.append(Finding(path, level, code, message))


def _check_path_value(
    report: Report, concept: Concept, value: Any, label: str
) -> None:
    if not isinstance(value, str) or not value.strip():
        report.add(
            concept.rel,
            "warning",
            "W-PATH",
            f"`{label}` must be a non-empty string",
        )
        return
    if not path_like(value):
        return
    candidates = resolve_field_candidates(report.bundle, concept.path, value)
    for candidate in candidates:
        if not candidate.exists():
            continue
        try:
            candidate.resolve().relative_to(report.bundle.resolve())
        except ValueError:
            report.add(
                concept.rel,
                "warning",
                "W-PATH",
                f"`{label}` points outside the bundle: {value!r}",
            )
        return
    report.add(
        concept.rel,
        "warning",
        "W-PATH",
        f"`{label}` points to a missing file: {value!r}",
    )


def _check_body_links(report: Report, concept: Concept) -> None:
    for target in extract_links(concept.body):
        status, resolved = resolve_link(report.bundle, concept.path, target)
        if status == "broken":
            report.add(
                concept.rel,
                "warning",
                "W-LINK",
                f"link target not found: {target!r}",
            )
        elif status == "outside":
            report.add(
                concept.rel,
                "warning",
                "W-LINK",
                f"link escapes the bundle: {target!r}",
            )


def _has_computation_block(body: str) -> bool:
    in_section = False
    for line in body.splitlines():
        if re.match(r"^#\s+", line):
            in_section = bool(re.match(r"^#\s+Computation\s*$", line, re.I))
            continue
        if not in_section:
            continue
        stripped = line.lstrip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            return True
        if line.startswith("    ") and stripped:
            return True
    return False


def _validate_attested(report: Report, concept: Concept) -> None:
    fm = concept.frontmatter
    runtime = fm.get("runtime")
    if not isinstance(runtime, str) or not runtime.strip():
        report.add(
            concept.rel,
            "warning",
            "W-AC-RUNTIME",
            "Attested Computation requires a non-empty `runtime`",
        )

    parameters = fm.get("parameters")
    if parameters is not None:
        if not isinstance(parameters, list):
            report.add(
                concept.rel,
                "warning",
                "W-AC-PARAMETERS",
                "`parameters` must be a list of {name, type, required} mappings",
            )
        else:
            for index, param in enumerate(parameters):
                label = f"parameters[{index}]"
                if not isinstance(param, dict):
                    report.add(
                        concept.rel,
                        "warning",
                        "W-AC-PARAMETERS",
                        f"{label} must be a mapping",
                    )
                    continue
                for key in ("name", "type"):
                    value = param.get(key)
                    if not isinstance(value, str) or not value.strip():
                        report.add(
                            concept.rel,
                            "warning",
                            "W-AC-PARAMETERS",
                            f"{label}.{key} must be a non-empty string",
                        )
                if "required" in param and not isinstance(param["required"], bool):
                    report.add(
                        concept.rel,
                        "warning",
                        "W-AC-PARAMETERS",
                        f"{label}.required must be a boolean",
                    )

    has_inline = _has_computation_block(concept.body)
    computation = fm.get("computation")
    if computation is not None:
        if not isinstance(computation, str) or not computation.strip():
            report.add(
                concept.rel,
                "warning",
                "W-AC-COMPUTATION",
                "`computation` must be a non-empty path",
            )
        if has_inline:
            report.add(
                concept.rel,
                "warning",
                "W-AC-COMPUTATION",
                "computation is both inline and file-backed; use one form",
            )
    elif not has_inline:
        report.add(
            concept.rel,
            "warning",
            "W-AC-COMPUTATION",
            "no computation found: add a `# Computation` code block or set `computation:`",
        )

    executor = fm.get("executor")
    if executor is None:
        report.add(
            concept.rel,
            "warning",
            "W-AC-EXECUTOR",
            "Attested Computation should declare `executor` (resource + receipt)",
        )
    elif not isinstance(executor, dict):
        report.add(
            concept.rel,
            "warning",
            "W-AC-EXECUTOR",
            "`executor` must be a mapping",
        )
    else:
        if not isinstance(executor.get("resource"), str) or not executor.get("resource"):
            report.add(
                concept.rel,
                "warning",
                "W-AC-EXECUTOR",
                "`executor.resource` must name run instructions or code",
            )
        receipt = executor.get("receipt")
        if receipt is None:
            report.add(
                concept.rel,
                "warning",
                "W-AC-RECEIPT",
                "`executor.receipt` must declare the fields a run returns",
            )
        elif not isinstance(receipt, list) or any(
            not isinstance(item, str) or not item.strip() for item in receipt
        ):
            report.add(
                concept.rel,
                "warning",
                "W-AC-RECEIPT",
                "`executor.receipt` must be a list of field names",
            )

    attester = fm.get("attester")
    if attester is None:
        report.add(
            concept.rel,
            "warning",
            "W-AC-ATTESTER",
            "Attested Computation should declare `attester.resource`",
        )
    elif not isinstance(attester, dict):
        report.add(
            concept.rel,
            "warning",
            "W-AC-ATTESTER",
            "`attester` must be a mapping",
        )
    elif not isinstance(attester.get("resource"), str) or not attester.get("resource"):
        report.add(
            concept.rel,
            "warning",
            "W-AC-ATTESTER",
            "`attester.resource` must name deterministic check code",
        )


def _validate_concept(report: Report, concept: Concept) -> None:
    fm = concept.frontmatter
    rel = concept.rel

    type_value = fm.get("type")
    if not isinstance(type_value, str) or not type_value.strip():
        report.add(
            rel,
            "error",
            "E-TYPE",
            "frontmatter `type` must be a non-empty string",
        )

    for key in ("title", "description"):
        value = fm.get(key)
        if value is None:
            report.add(
                rel,
                "warning",
                "W-RECOMMENDED",
                f"`{key}` is recommended; index.md and search use it",
            )
        elif not isinstance(value, str) or not value.strip():
            report.add(
                rel,
                "warning",
                "W-FIELD-SHAPE",
                f"`{key}` must be a non-empty string when present",
            )

    if "resource" in fm and (
        not isinstance(fm["resource"], str) or not fm["resource"].strip()
    ):
        report.add(
            rel,
            "warning",
            "W-FIELD-SHAPE",
            "`resource` must be a non-empty string when present",
        )
    if "resource" in fm:
        _check_path_value(report, concept, fm.get("resource"), "resource")

    tags = fm.get("tags")
    if tags is not None:
        if not isinstance(tags, list):
            report.add(
                rel,
                "warning",
                "W-TAGS",
                "`tags` should be a YAML list of short strings",
            )
        elif any(not isinstance(tag, str) or not tag.strip() for tag in tags):
            report.add(
                rel,
                "warning",
                "W-TAGS",
                "`tags` entries must be non-empty strings",
            )

    status = fm.get("status")
    if status is not None and (
        not isinstance(status, str) or status not in STATUS_VALUES
    ):
        report.add(
            rel,
            "warning",
            "W-STATUS",
            "`status` must be one of draft | stable | deprecated",
        )

    generated = fm.get("generated")
    if generated is None:
        if "timestamp" in fm:
            report.add(
                rel,
                "warning",
                "W-LEGACY",
                "v0.1 `timestamp` found; use `generated: {by, at}`",
            )
    elif not isinstance(generated, dict):
        report.add(
            rel,
            "warning",
            "W-GENERATED",
            "`generated` must be a {by, at} mapping",
        )
    else:
        by = generated.get("by")
        if not isinstance(by, str) or not by.strip():
            report.add(
                rel,
                "warning",
                "W-ACTOR",
                "`generated.by` must be an actor "
                "(<producer>/<version>, human:<id>, or process:<id>)",
            )
        elif not _ACTOR_RE.match(by.strip()):
            report.add(
                rel,
                "warning",
                "W-ACTOR",
                f"`generated.by` does not follow the actor convention: {by!r}",
            )
        if "at" in generated and parse_timestamp(generated["at"]) is None:
            report.add(
                rel,
                "warning",
                "W-TIMESTAMP",
                "`generated.at` must be ISO 8601 with an explicit UTC offset",
            )

    if "verified" in fm:
        raw_verified = fm["verified"]
        if not isinstance(raw_verified, (dict, list)):
            report.add(
                rel,
                "warning",
                "W-VERIFIED",
                "`verified` must be a mapping or a list of {by, at} mappings",
            )
        elif isinstance(raw_verified, list) and not normalize_verified(fm):
            report.add(
                rel,
                "warning",
                "W-VERIFIED",
                "`verified` list has no {by, at} mappings",
            )
        for index, event in enumerate(normalize_verified(fm)):
            label = f"verified[{index}]"
            by = event.get("by")
            if not isinstance(by, str) or not by.strip():
                report.add(
                    rel,
                    "warning",
                    "W-ACTOR",
                    f"`{label}.by` must be an actor",
                )
            elif not _ACTOR_RE.match(by.strip()):
                report.add(
                    rel,
                    "warning",
                    "W-ACTOR",
                    f"`{label}.by` does not follow the actor convention: {by!r}",
                )
            if "at" in event and parse_timestamp(event["at"]) is None:
                report.add(
                    rel,
                    "warning",
                    "W-TIMESTAMP",
                    f"`{label}.at` must be ISO 8601 with an explicit UTC offset",
                )

    if "stale_after" in fm and parse_timestamp(fm["stale_after"]) is None:
        report.add(
            rel,
            "warning",
            "W-TIMESTAMP",
            "`stale_after` must be an absolute ISO 8601 instant with an offset",
        )

    source_ids: set[str] = set()
    sources = fm.get("sources")
    if sources is not None:
        if isinstance(sources, list):
            entries = sources
        elif isinstance(sources, dict):
            entries = [sources]
            report.add(
                rel,
                "warning",
                "W-SOURCES",
                "`sources` should be a list of mappings",
            )
        else:
            entries = []
            report.add(
                rel,
                "warning",
                "W-SOURCES",
                "`sources` must be a list of mappings",
            )
        for index, entry in enumerate(entries):
            label = f"sources[{index}]"
            if not isinstance(entry, dict):
                report.add(
                    rel, "warning", "W-SOURCES", f"`{label}` must be a mapping"
                )
                continue
            source_id = entry.get("id")
            if source_id is not None:
                if not isinstance(source_id, str) or not source_id.strip():
                    report.add(
                        rel,
                        "warning",
                        "W-SOURCE-ID",
                        f"`{label}.id` must be a non-empty string",
                    )
                elif source_id in source_ids:
                    report.add(
                        rel,
                        "warning",
                        "W-SOURCE-ID",
                        f"duplicate source id: {source_id!r}",
                    )
                else:
                    source_ids.add(source_id)
            if "resource" not in entry:
                report.add(
                    rel,
                    "warning",
                    "W-SOURCE-RESOURCE",
                    f"`{label}.resource` is required",
                )
            else:
                _check_path_value(
                    report, concept, entry.get("resource"), f"{label}.resource"
                )
            if "usage_count" in entry and not isinstance(
                entry["usage_count"], (int, float)
            ):
                report.add(
                    rel,
                    "warning",
                    "W-SOURCE-SIGNAL",
                    f"`{label}.usage_count` should be a number",
                )
            if "last_modified" in entry and parse_timestamp(
                entry["last_modified"]
            ) is None:
                report.add(
                    rel,
                    "warning",
                    "W-TIMESTAMP",
                    f"`{label}.last_modified` must be ISO 8601 with an offset",
                )
            if "author" in entry and not isinstance(entry["author"], str):
                report.add(
                    rel,
                    "warning",
                    "W-SOURCE-SIGNAL",
                    f"`{label}.author` should be an actor string",
                )
            if "usage_window" in entry:
                _validate_usage_window(
                    report, rel, entry["usage_window"], f"{label}.usage_window"
                )

    if "usage_window" in fm:
        _validate_usage_window(
            report, rel, fm["usage_window"], "usage_window"
        )

    footnote_body = strip_fenced(concept.body)
    used_footnotes = set(_FOOTNOTE_USE_RE.findall(footnote_body)) - set(
        _FOOTNOTE_DEF_RE.findall(footnote_body)
    )
    for label in sorted(used_footnotes):
        if label not in source_ids:
            report.add(
                rel,
                "warning",
                "W-FOOTNOTE",
                f"footnote [^{label}] has no matching sources[].id",
            )
    if "# Citations" in strip_fenced(concept.body):
        report.add(
            rel,
            "warning",
            "W-LEGACY",
            "v0.1 `# Citations` section found; move provenance into `sources`",
        )

    _check_body_links(report, concept)

    if "computation" in fm:
        _check_path_value(report, concept, fm.get("computation"), "computation")
    for key in ("executor", "attester"):
        value = fm.get(key)
        if isinstance(value, dict) and "resource" in value:
            _check_path_value(
                report, concept, value.get("resource"), f"{key}.resource"
            )

    if concept.type == "Attested Computation":
        _validate_attested(report, concept)


def _validate_usage_window(
    report: Report, rel: str, value: Any, label: str
) -> None:
    if not isinstance(value, dict):
        report.add(
            rel, "warning", "W-USAGE-WINDOW", f"`{label}` must be a {{from, to}} mapping"
        )
        return
    for key in ("from", "to"):
        if key not in value:
            report.add(
                rel,
                "warning",
                "W-USAGE-WINDOW",
                f"`{label}.{key}` is required",
            )
        elif parse_timestamp(value[key]) is None:
            report.add(
                rel,
                "warning",
                "W-TIMESTAMP",
                f"`{label}.{key}` must be ISO 8601 with an offset",
            )


def _validate_index(report: Report, path: Path) -> None:
    bundle = report.bundle
    rel = rel_posix(path, bundle)
    try:
        doc = parse_document(path, bundle)
    except KnowledgeError as exc:
        report.add(rel, "error", "E-INDEX", str(exc))
        return

    is_root = path.parent.resolve() == bundle.resolve()
    if doc.has_frontmatter:
        allowed = {"format_version"} if is_root else set()
        extra = [key for key in doc.frontmatter if key not in allowed]
        if extra or not is_root:
            report.add(
                rel,
                "warning",
                "W-INDEX-FRONTMATTER",
                "index.md has no frontmatter except an optional bundle-root `format_version`",
            )
        version = doc.frontmatter.get("format_version")
        if version is not None and not isinstance(version, str):
            report.add(
                rel,
                "warning",
                "W-INDEX-FRONTMATTER",
                "`format_version` must be a string",
            )

    body = doc.body.strip()
    if not body:
        report.add(rel, "warning", "W-INDEX-SHAPE", "index.md is empty")
    else:
        if not re.search(r"^#\s+\S", body, re.M):
            report.add(
                rel,
                "warning",
                "W-INDEX-SHAPE",
                "index.md should group entries under `#` headings",
            )
        entry_re = re.compile(
            r"^\s*(?:[*-+]|\d+\.)\s+\[[^\]]+\]\([^)]+\)", re.M
        )
        if not entry_re.search(body):
            report.add(
                rel,
                "warning",
                "W-INDEX-SHAPE",
                "index.md should list concepts as markdown links",
            )
    for target in extract_links(body):
        status, _ = resolve_link(bundle, path, target)
        if status == "broken":
            report.add(
                rel, "warning", "W-LINK", f"link target not found: {target!r}"
            )
        elif status == "outside":
            report.add(
                rel, "warning", "W-LINK", f"link escapes the bundle: {target!r}"
            )


def _validate_log(report: Report, path: Path) -> None:
    bundle = report.bundle
    rel = rel_posix(path, bundle)
    try:
        doc = parse_document(path, bundle)
    except KnowledgeError as exc:
        report.add(rel, "error", "E-LOG", str(exc))
        return

    headings = re.findall(r"^##\s+(.+?)\s*$", doc.body, re.M)
    if not headings:
        report.add(
            rel,
            "warning",
            "W-LOG-SHAPE",
            "log.md should group entries under ISO `YYYY-MM-DD` headings",
        )
    dates: list[str] = []
    for heading in headings:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", heading):
            report.add(
                rel,
                "warning",
                "W-LOG-DATE",
                f"log heading is not ISO YYYY-MM-DD: {heading!r}",
            )
            continue
        try:
            datetime.strptime(heading, "%Y-%m-%d")
        except ValueError:
            report.add(
                rel,
                "warning",
                "W-LOG-DATE",
                f"log heading is not a valid date: {heading!r}",
            )
            continue
        dates.append(heading)
    if dates != sorted(dates, reverse=True):
        report.add(
            rel,
            "warning",
            "W-LOG-ORDER",
            "log entries should be newest first",
        )

    for target in extract_links(doc.body):
        status, _ = resolve_link(bundle, path, target)
        if status == "broken":
            report.add(
                rel, "warning", "W-LINK", f"link target not found: {target!r}"
            )
        elif status == "outside":
            report.add(
                rel, "warning", "W-LINK", f"link escapes the bundle: {target!r}"
            )


def validate_bundle(
    bundle: Path, now: datetime, warn_missing_index: bool = False
) -> Report:
    bundle = bundle.resolve()
    if not bundle.is_dir():
        raise KnowledgeError(f"bundle directory not found: {bundle}")
    report = Report(bundle, now)
    concept_dirs: set[Path] = set()

    for path in iter_markdown(bundle):
        rel = rel_posix(path, bundle)
        if path.name == "index.md":
            _validate_index(report, path)
            continue
        if path.name == "log.md":
            _validate_log(report, path)
            continue
        concept_dirs.add(path.parent)
        try:
            doc = parse_document(path, bundle)
        except KnowledgeError as exc:
            report.add(rel, "error", "E-PARSE", str(exc))
            continue
        if not doc.has_frontmatter:
            report.add(
                rel,
                "error",
                "E-NO-FRONTMATTER",
                "concept document must start with a YAML frontmatter block",
            )
            continue
        concept = Concept(path, doc.rel, doc.frontmatter, doc.body)
        report.concepts.append(concept)
        _validate_concept(report, concept)

    if warn_missing_index:
        for directory in sorted(concept_dirs):
            index_path = directory / "index.md"
            if not index_path.exists():
                report.add(
                    rel_posix(index_path, bundle),
                    "warning",
                    "W-NO-INDEX",
                    "directory has concepts but no index.md",
                )

    return report


# ---------------------------------------------------------------------------
# Index generation
# ---------------------------------------------------------------------------


def _index_target(name: str) -> str:
    if any(char in name for char in " ()<>"):
        return f"<{name}>"
    return name


def _escape_link_text(text: str) -> str:
    return one_line(text).replace("]", "\\]")


def _render_index(
    bundle: Path,
    directory: Path,
    concepts_by_dir: dict[Path, list[Concept]],
    content_dirs: set[Path],
    frontmatter: dict[str, Any],
) -> str:
    concepts = concepts_by_dir.get(directory, [])
    groups: dict[str, list[Concept]] = defaultdict(list)
    for concept in concepts:
        groups[concept.type or "Other"].append(concept)

    sections: list[str] = []
    for group in sorted(groups):
        lines = [f"# {group}", ""]
        for concept in sorted(
            groups[group], key=lambda item: (item.title.casefold(), item.id)
        ):
            description = (
                f" - {one_line(concept.description)}" if concept.description else ""
            )
            lines.append(
                f"* [{_escape_link_text(concept.title)}]"
                f"({_index_target(concept.path.name)}){description}"
            )
        sections.append("\n".join(lines))

    subdirs = sorted(
        [
            child
            for child in directory.iterdir()
            if child.is_dir() and child in content_dirs
        ],
        key=lambda item: item.name.casefold(),
    )
    if subdirs:
        lines = ["# Subdirectories", ""]
        for child in subdirs:
            child_concepts = concepts_by_dir.get(child, [])
            description = ""
            if len(child_concepts) == 1 and child_concepts[0].description:
                description = f" - {one_line(child_concepts[0].description)}"
            lines.append(
                f"* [{child.name}]({_index_target(child.name + '/index.md')})"
                f"{description}"
            )
        sections.append("\n".join(lines))

    body = "\n\n".join(sections)
    if body:
        body += "\n"
    prefix = dump_frontmatter(frontmatter) if frontmatter else ""
    return prefix + body


def plan_indexes(
    bundle: Path, now: datetime
) -> tuple[list[dict[str, Any]], list[str]]:
    bundle = bundle.resolve()
    if not bundle.is_dir():
        raise KnowledgeError(f"bundle directory not found: {bundle}")
    concepts, _ = load_concepts(bundle, now)
    concepts_by_dir: dict[Path, list[Concept]] = defaultdict(list)
    for concept in concepts:
        concepts_by_dir[concept.path.parent].append(concept)

    content_dirs: set[Path] = set()
    for directory in concepts_by_dir:
        current = directory
        while True:
            content_dirs.add(current)
            if current == bundle:
                break
            current = current.parent

    plan: list[dict[str, Any]] = []
    notes: list[str] = []
    for directory in sorted(content_dirs, key=lambda item: str(item)):
        index_path = directory / "index.md"
        frontmatter: dict[str, Any] = {}
        if index_path.exists():
            try:
                existing = parse_document(index_path, bundle)
            except KnowledgeError as exc:
                notes.append(f"{rel_posix(index_path, bundle)}: {exc}")
                existing = None
            if existing is not None and existing.has_frontmatter:
                if directory == bundle:
                    frontmatter = dict(existing.frontmatter)
                else:
                    notes.append(
                        f"{rel_posix(index_path, bundle)}: dropped non-root "
                        "index frontmatter (the format allows it only at the bundle root)"
                    )
        rendered = _render_index(
            bundle, directory, concepts_by_dir, content_dirs, frontmatter
        )
        if not rendered.replace("\n", "").strip():
            continue
        current = index_path.read_text(encoding="utf-8") if index_path.exists() else ""
        plan.append(
            {
                "path": rel_posix(index_path, bundle),
                "changed": current != rendered,
                "text": rendered,
                "exists": index_path.exists(),
            }
        )
    return plan, notes


# ---------------------------------------------------------------------------
# Log updates
# ---------------------------------------------------------------------------


def _append_log_body(body: str, entry: str, date_str: str) -> str:
    heading_re = re.compile(r"^##\s+(\S+)\s*$", re.M)
    matches = list(heading_re.finditer(body))
    for index, match in enumerate(matches):
        if match.group(1) != date_str:
            continue
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(body)
        section = body[start:end].rstrip()
        replacement = section + ("\n\n" if section else "\n") + entry + "\n\n"
        return body[:start] + replacement + body[end:]

    block = f"## {date_str}\n\n{entry}\n\n"
    if matches:
        insert_at = matches[0].start()
        return body[:insert_at] + block + body[insert_at:]
    body = body.rstrip()
    return (body + "\n\n" if body else "") + block


def append_log(
    bundle: Path, rel_file: str, message: str, kind: str, date_str: str
) -> Path:
    bundle = bundle.resolve()
    path = (bundle / rel_file).resolve()
    try:
        path.relative_to(bundle)
    except ValueError as exc:
        raise KnowledgeError(f"log path escapes the bundle: {rel_file}") from exc
    path.parent.mkdir(parents=True, exist_ok=True)

    if path.exists():
        doc = parse_document(path, bundle)
        frontmatter, body = dict(doc.frontmatter), doc.body
    else:
        frontmatter, body = {}, "# Update Log\n\n"

    entry = f"* **{kind}**: {one_line(message)}"
    body = _append_log_body(body, entry, date_str)
    if frontmatter:
        path.write_text(dump_frontmatter(frontmatter) + body, encoding="utf-8")
    else:
        path.write_text(body, encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------


def _summary_counts(concepts: list[Concept], now: datetime) -> dict[str, int]:
    return {
        "concepts": len(concepts),
        "stale": sum(1 for concept in concepts if is_stale(concept.frontmatter, now)),
        "unverified": sum(
            1 for concept in concepts if trust_tier(concept.frontmatter) == "unverified"
        ),
        "deprecated": sum(
            1
            for concept in concepts
            if concept.frontmatter.get("status") == "deprecated"
        ),
    }


def cmd_where(args: argparse.Namespace) -> int:
    start = Path(args.start).resolve() if args.start else Path.cwd()
    project, global_path, repo = default_bundle_paths(start)
    selected = existing_default_bundle(start)
    write_scope, write_path = write_default_bundle(start)
    project_exists = bool(project and project.is_dir())
    global_exists = global_path.is_dir()
    payload = {
        "repo": str(repo) if repo else None,
        "project": {
            "path": str(project) if project else None,
            "exists": project_exists,
        },
        "global": {"path": str(global_path), "exists": global_exists},
        "selected": (
            {"scope": selected[0], "path": str(selected[1])}
            if selected is not None
            else None
        ),
        "write_default": {"scope": write_scope, "path": str(write_path)},
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"repo     {repo if repo else '-'}")
        print(
            f"project  {project if project else '-'}  "
            f"{'exists' if project_exists else 'missing'}"
        )
        print(
            f"global   {global_path}  "
            f"{'exists' if global_exists else 'missing'}"
        )
        if selected is not None:
            print(f"use      {selected[1]}  ({selected[0]})")
        else:
            print("use      none")
            print(f"write    {write_path}  ({write_scope}; run `init` to create)")
    return 0 if selected is not None else 1


def cmd_init(args: argparse.Namespace) -> int:
    using_default = _is_default_bundle_arg(args.bundle)
    bundle = resolve_cli_bundle(args.bundle, allow_missing=True)
    if using_default:
        print(f"using default bundle: {bundle}")
    bundle.mkdir(parents=True, exist_ok=True)
    index_path = bundle / "index.md"
    log_path = bundle / "log.md"
    name = args.name or bundle.name
    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    if not index_path.exists() or args.force:
        index_path.write_text(
            dump_frontmatter({"format_version": FORMAT_VERSION})
            + f"# {name}\n\nKnowledge bundle format v{FORMAT_VERSION}.\n",
            encoding="utf-8",
        )
    if not log_path.exists() or args.force:
        log_path.write_text(
            f"# Bundle Update Log\n\n## {date_str}\n\n"
            f"* **Initialization**: Created knowledge bundle `{name}`.\n",
            encoding="utf-8",
        )
    print(f"initialized knowledge bundle at {bundle}")
    return 0


def _concept_path(bundle: Path, concept_id: str) -> Path:
    raw = concept_id.strip().lstrip("/")
    if raw.endswith(".md"):
        raw = raw[:-3]
    parts = [part for part in raw.split("/") if part]
    if not parts:
        raise KnowledgeError("concept id is empty")
    for part in parts:
        if part in (".", "..") or not re.fullmatch(
            r"[A-Za-z0-9_][A-Za-z0-9_.-]*", part
        ):
            raise KnowledgeError(f"invalid concept id segment: {part!r}")
    if parts[-1] in ("index", "log"):
        raise KnowledgeError("index and log are reserved filenames, not concepts")
    return bundle.joinpath(*parts[:-1], parts[-1] + ".md")


def _fence_language(runtime: str) -> str:
    return {
        "bigquery": "sql",
        "postgres": "sql",
        "dbt": "sql",
        "duckdb": "sql",
        "python": "python",
        "looker": "lookml",
    }.get(runtime.casefold(), "")


def _parse_parameter(raw: str) -> dict[str, Any]:
    parts = raw.split(":", 2)
    if len(parts) < 2 or not parts[0].strip() or not parts[1].strip():
        raise KnowledgeError(
            f"--param expects name:type[:required], got {raw!r}"
        )
    required = True
    if len(parts) == 3:
        required = parts[2].strip().casefold() not in {
            "false",
            "no",
            "0",
            "optional",
        }
    return {
        "name": parts[0].strip(),
        "type": parts[1].strip(),
        "required": required,
    }


def cmd_new(args: argparse.Namespace) -> int:
    bundle = resolve_cli_bundle(args.bundle)
    if not bundle.is_dir():
        raise KnowledgeError(f"bundle directory not found: {bundle} (run `init` first)")
    path = _concept_path(bundle, args.concept_id)
    rel = rel_posix(path, bundle)
    if path.exists() and not args.force:
        raise KnowledgeError(f"refusing to overwrite existing concept: {rel}")

    concept_type = args.concept_type.strip()
    if not concept_type:
        raise KnowledgeError("--type must be non-empty")
    # `type: Attested Computation` implies the computation contract. Switching
    # automatically avoids silently ignoring --runtime/--executor/--attester.
    template = "computation" if concept_type == "Attested Computation" else args.template
    if template == "computation" and concept_type != "Attested Computation":
        raise KnowledgeError(
            "--template computation requires --type 'Attested Computation'"
        )
    if template == "basic" and any(
        [args.runtime, args.param, args.computation, args.executor, args.attester]
    ):
        raise KnowledgeError(
            "--runtime/--param/--computation/--executor/--attester require "
            "--template computation"
        )

    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    frontmatter: dict[str, Any] = {
        "type": concept_type,
        "title": args.title or slug_title(path.stem),
    }
    if args.description:
        frontmatter["description"] = one_line(args.description)
    if args.resource:
        frontmatter["resource"] = args.resource
    tags = [tag.strip() for tag in args.tags.split(",") if tag.strip()]
    if tags:
        frontmatter["tags"] = tags
    if args.status:
        frontmatter["status"] = args.status
    frontmatter["generated"] = {"by": args.actor, "at": now}

    if template == "computation":
        if not args.runtime:
            raise KnowledgeError("Attested Computation requires --runtime")
        frontmatter["runtime"] = args.runtime
        if args.param:
            frontmatter["parameters"] = [
                _parse_parameter(raw) for raw in args.param
            ]
        if args.computation:
            frontmatter["computation"] = args.computation
        if args.executor:
            receipt = [
                item.strip() for item in args.receipt.split(",") if item.strip()
            ]
            frontmatter["executor"] = {
                "resource": args.executor,
                "receipt": receipt or ["result"],
            }
        if args.attester:
            frontmatter["attester"] = {"resource": args.attester}

        if args.body_file:
            try:
                body = args.body_file.read_text(encoding="utf-8")
            except OSError as exc:
                raise KnowledgeError(f"cannot read --body-file: {exc}") from exc
        elif args.computation:
            body = (
                "# Computation\n\n"
                f"The sanctioned computation lives in `{args.computation}`.\n"
            )
        else:
            language = _fence_language(args.runtime)
            comment = "#" if language == "python" else "--"
            body = (
                "# Computation\n\n"
                f"```{language}\n"
                f"{comment} Replace with the sanctioned computation. "
                "Only declared parameters may be bound.\n"
                "```\n"
            )
    elif args.body_file:
        try:
            body = args.body_file.read_text(encoding="utf-8")
        except OSError as exc:
            raise KnowledgeError(f"cannot read --body-file: {exc}") from exc
    else:
        body = (
            "# Overview\n\n"
            "Describe what this concept is, what it represents, and how it is used.\n"
        )

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dump_frontmatter(frontmatter) + body, encoding="utf-8")
    print(f"created {rel}")

    if args.index:
        plan, _ = plan_indexes(bundle, datetime.now(timezone.utc))
        changed = [item for item in plan if item["changed"]]
        for item in changed:
            (bundle / item["path"]).write_text(item["text"], encoding="utf-8")
        print(f"updated {len(changed)} index.md file(s)")
    if args.log:
        log_path = append_log(
            bundle,
            "log.md",
            f"Created [{frontmatter['title']}](/{rel}).",
            "Creation",
            datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        )
        print(f"updated {rel_posix(log_path, bundle)}")
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    now = parse_now(args.now)
    bundle = resolve_cli_bundle(args.bundle)
    report = validate_bundle(
        bundle, now, warn_missing_index=args.warn_missing_index
    )
    errors = [item for item in report.findings if item.level == "error"]
    warnings = [item for item in report.findings if item.level == "warning"]
    counts = _summary_counts(report.concepts, now)

    if args.json:
        payload = {
            "tool": "knowledge.py",
            "format_version": FORMAT_VERSION,
            "bundle": str(report.bundle),
            "now": now.isoformat(),
            "conformant": not errors,
            "summary": {
                **counts,
                "errors": len(errors),
                "warnings": len(warnings),
            },
            "diagnostics": [
                {
                    "path": item.path,
                    "level": item.level,
                    "code": item.code,
                    "message": item.message,
                }
                for item in report.findings
            ],
            "concepts": [
                concept.summary(now) for concept in report.concepts
            ],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        grouped: dict[str, list[Finding]] = defaultdict(list)
        for item in report.findings:
            grouped[item.path].append(item)
        for path in sorted(grouped):
            print(path)
            for item in grouped[path]:
                print(f"  {item.level:<7} {item.code}: {item.message}")
        if report.findings:
            print()
        print(
            f"Summary: {counts['concepts']} concept(s), {len(errors)} error(s), "
            f"{len(warnings)} warning(s) "
            f"({counts['stale']} stale, {counts['unverified']} unverified, "
            f"{counts['deprecated']} deprecated)"
        )
        if not errors:
            print("Conformant with format v0.2 (warnings are advisory).")

    if errors:
        return 1
    if args.strict and warnings:
        return 1
    return 0


def cmd_index(args: argparse.Namespace) -> int:
    bundle = resolve_cli_bundle(args.bundle)
    plan, notes = plan_indexes(bundle, datetime.now(timezone.utc))
    changed = [item for item in plan if item["changed"]]
    unchanged = [item for item in plan if not item["changed"]]

    if args.write:
        for item in changed:
            path = Path(bundle).resolve() / item["path"]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(item["text"], encoding="utf-8")

    if args.json:
        payload = {
            "written": [item["path"] for item in changed] if args.write else [],
            "changed": [item["path"] for item in changed],
            "unchanged": [item["path"] for item in unchanged],
            "notes": notes,
            "checked": True,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        for note in notes:
            print(f"note: {note}", file=sys.stderr)
        if changed:
            verb = "wrote" if args.write else "would write"
            print(f"{verb} {len(changed)} index.md file(s):")
            for item in changed:
                print(f"  {item['path']}")
        else:
            print("index.md files are up to date")
        if unchanged and not changed:
            print(f"  ({len(unchanged)} unchanged)")

    if args.check and changed:
        return 1
    return 0


def _filter_concepts(
    concepts: list[Concept], args: argparse.Namespace, now: datetime
) -> list[Concept]:
    selected = concepts
    if args.concept_type:
        wanted = args.concept_type.casefold()
        selected = [
            concept for concept in selected if concept.type.casefold() == wanted
        ]
    if args.tag:
        wanted = args.tag.casefold()
        selected = [
            concept
            for concept in selected
            if any(tag.casefold() == wanted for tag in concept.tags)
        ]
    if args.status:
        selected = [
            concept for concept in selected if concept.status == args.status
        ]
    if args.trust:
        selected = [
            concept
            for concept in selected
            if trust_tier(concept.frontmatter) == args.trust
        ]
    if args.stale:
        selected = [
            concept
            for concept in selected
            if is_stale(concept.frontmatter, now)
        ]
    return selected


def cmd_list(args: argparse.Namespace) -> int:
    now = parse_now(args.now)
    bundle = resolve_cli_bundle(args.bundle)
    concepts, skipped = load_concepts(bundle, now)
    concepts = _filter_concepts(concepts, args, now)
    concepts.sort(key=lambda concept: concept.id)

    rows = [concept.summary(now) for concept in concepts]
    if args.json:
        print(
            json.dumps(
                {"concepts": rows, "skipped": skipped},
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    if not args.no_header:
        print("ID\tTYPE\tTITLE\tSTATUS\tTRUST\tSTALE\tTAGS\tDESCRIPTION")
    for row in rows:
        print(
            "\t".join(
                [
                    row["id"],
                    row["type"],
                    one_line(row["title"]),
                    row["status"],
                    row["trust"],
                    "yes" if row["stale"] else "no",
                    ",".join(row["tags"]),
                    row["description"],
                ]
            )
        )
    for item in skipped:
        print(
            f"warning: skipped {item['path']}: {item['error']}",
            file=sys.stderr,
        )
    return 0


def _links_for(
    bundle: Path, concept: Concept
) -> list[dict[str, Any]]:
    links: list[dict[str, Any]] = []
    for target in extract_links(concept.body):
        status, resolved = resolve_link(bundle, concept.path, target)
        if status is None:
            continue
        target_id = None
        if (
            resolved is not None
            and resolved.suffix == ".md"
            and resolved.name not in RESERVED_FILENAMES
        ):
            target_id = concept_id_from_rel(resolved.as_posix())
        links.append(
            {
                "target": target,
                "id": target_id,
                "resolved": status == "ok" and target_id is not None,
            }
        )
    return links


def _show_payload(
    bundle: Path, concepts: list[Concept], concept: Concept, now: datetime
) -> dict[str, Any]:
    backlinks = []
    for other in concepts:
        if other.id == concept.id:
            continue
        for link in _links_for(bundle, other):
            if link["id"] == concept.id:
                backlinks.append(other.id)
                break
    return {
        **concept.summary(now),
        "frontmatter": concept.frontmatter,
        "body": concept.body,
        "verified": normalize_verified(concept.frontmatter),
        "links": _links_for(bundle, concept),
        "backlinks": sorted(set(backlinks)),
    }


def cmd_show(args: argparse.Namespace) -> int:
    now = parse_now(args.now)
    bundle = resolve_cli_bundle(args.bundle)
    concepts, skipped = load_concepts(bundle, now)
    wanted = args.concept_id.strip().lstrip("/")
    if wanted.endswith(".md"):
        wanted = wanted[:-3]
    concept = next((item for item in concepts if item.id == wanted), None)
    if concept is None:
        for item in skipped:
            if concept_id_from_rel(item["path"]) == wanted:
                raise KnowledgeError(f"{wanted}: {item['error']}")
        raise KnowledgeError(f"concept not found: {wanted}")

    if args.json:
        print(
            json.dumps(
                _show_payload(bundle, concepts, concept, now),
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print(concept.path.read_text(encoding="utf-8-sig"), end="")
    return 0


def _snippet(text: str, query: str, width: int = 100) -> str:
    flat = one_line(text)
    position = flat.casefold().find(query.casefold())
    if position < 0:
        return flat[:width]
    start = max(0, position - width // 3)
    end = min(len(flat), position + len(query) + width // 2)
    prefix = "…" if start else ""
    suffix = "…" if end < len(flat) else ""
    return f"{prefix}{flat[start:end]}{suffix}"


def cmd_search(args: argparse.Namespace) -> int:
    now = parse_now(args.now)
    bundle = resolve_cli_bundle(args.bundle)
    concepts, skipped = load_concepts(bundle, now)
    query = args.query.casefold()
    scored: list[tuple[int, Concept, str]] = []
    for concept in concepts:
        fields = [
            (concept.title, 8),
            (concept.id, 5),
            (" ".join(concept.tags), 5),
            (concept.description, 4),
            (concept.body, 1),
        ]
        score = 0
        first_match = ""
        for text, weight in fields:
            if not text:
                continue
            occurrences = text.casefold().count(query)
            if occurrences:
                score += occurrences * weight
                if not first_match:
                    first_match = text
        if score:
            scored.append((score, concept, first_match))
    scored.sort(key=lambda item: (-item[0], item[1].id))
    scored = scored[: args.limit]

    if args.json:
        print(
            json.dumps(
                {
                    "query": args.query,
                    "results": [
                        {
                            **concept.summary(now),
                            "score": score,
                            "snippet": _snippet(text, args.query),
                        }
                        for score, concept, text in scored
                    ],
                    "skipped": skipped,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    print("SCORE\tID\tTITLE\tSNIPPET")
    for score, concept, text in scored:
        print(
            f"{score}\t{concept.id}\t{one_line(concept.title)}\t"
            f"{_snippet(text, args.query)}"
        )
    for item in skipped:
        print(
            f"warning: skipped {item['path']}: {item['error']}",
            file=sys.stderr,
        )
    return 0


def _dot_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def cmd_graph(args: argparse.Namespace) -> int:
    now = parse_now(args.now)
    bundle = resolve_cli_bundle(args.bundle)
    concepts, skipped = load_concepts(bundle, now)
    nodes = [concept.summary(now) for concept in concepts]
    edges: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for concept in concepts:
        for link in _links_for(bundle, concept):
            target = link["id"] or link["target"]
            key = (concept.id, str(target))
            if key in seen:
                continue
            seen.add(key)
            edges.append(
                {
                    "source": concept.id,
                    "target": target,
                    "resolved": link["resolved"],
                }
            )

    if args.format == "dot":
        print("digraph knowledge {")
        print("  rankdir=LR;")
        for node in nodes:
            print(
                f'  "{_dot_escape(node["id"])}" '
                f'[label="{_dot_escape(node["title"])}", '
                f'shape=box, tooltip="{_dot_escape(node["type"])}"];'
            )
        for edge in edges:
            if edge["resolved"]:
                print(
                    f'  "{_dot_escape(edge["source"])}" -> '
                    f'"{_dot_escape(str(edge["target"]))}";'
                )
        print("}")
    else:
        print(
            json.dumps(
                {"nodes": nodes, "edges": edges, "skipped": skipped},
                ensure_ascii=False,
                indent=2,
            )
        )
    return 0


def cmd_log(args: argparse.Namespace) -> int:
    date_str = args.date or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    try:
        datetime.strptime(date_str, "%Y-%m-%d")
    except ValueError as exc:
        raise KnowledgeError(f"--date must be YYYY-MM-DD, got {date_str!r}") from exc
    bundle = resolve_cli_bundle(args.bundle)
    path = append_log(
        bundle, args.file, args.message, args.kind, date_str
    )
    print(f"updated {path}")
    return 0


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="knowledge.py",
        description=(
            "Create, validate, and consume knowledge bundles (format v0.2)."
        ),
    )
    parser.add_argument(
        "--version", action="version", version=f"knowledge.py 1.0 (format v{FORMAT_VERSION})"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser(
        "init", help="create a bundle skeleton (default: project/global path)"
    )
    init_parser.add_argument("bundle", nargs="?", type=Path, help=BUNDLE_HELP)
    init_parser.add_argument("--name", help="display name (default: directory name)")
    init_parser.add_argument(
        "--force", action="store_true", help="overwrite existing index.md/log.md"
    )
    init_parser.set_defaults(func=cmd_init)

    where_parser = subparsers.add_parser(
        "where", help="resolve the default project/global bundle path"
    )
    where_parser.add_argument(
        "--start", help="directory to start repo discovery from (default: cwd)"
    )
    where_parser.add_argument("--json", action="store_true")
    where_parser.set_defaults(func=cmd_where)

    new_parser = subparsers.add_parser("new", help="create one concept document")
    new_parser.add_argument("bundle", type=Path, help=BUNDLE_HELP)
    new_parser.add_argument("concept_id", help="e.g. tables/orders")
    new_parser.add_argument("--type", dest="concept_type", required=True)
    new_parser.add_argument("--title")
    new_parser.add_argument("--description", default="")
    new_parser.add_argument("--tags", default="", help="comma-separated")
    new_parser.add_argument("--resource")
    new_parser.add_argument(
        "--status", choices=["draft", "stable", "deprecated"]
    )
    new_parser.add_argument(
        "--actor",
        default="knowledge-skill/1.0",
        help="generated.by actor (default: knowledge-skill/1.0)",
    )
    new_parser.add_argument(
        "--template", choices=["basic", "computation"], default="basic"
    )
    new_parser.add_argument("--runtime", help="required for the computation template")
    new_parser.add_argument(
        "--param",
        action="append",
        default=[],
        help="name:type[:required] (repeatable)",
    )
    new_parser.add_argument("--computation", help="path to a computation file")
    new_parser.add_argument("--executor", help="path to run instructions/code")
    new_parser.add_argument("--attester", help="path to deterministic check code")
    new_parser.add_argument(
        "--receipt", default="result", help="comma-separated receipt fields"
    )
    new_parser.add_argument("--body-file", type=Path)
    new_parser.add_argument("--force", action="store_true")
    new_parser.add_argument(
        "--index", action="store_true", help="regenerate index.md files after writing"
    )
    new_parser.add_argument(
        "--log", action="store_true", help="append a Creation entry to log.md"
    )
    new_parser.set_defaults(func=cmd_new)

    validate_parser = subparsers.add_parser(
        "validate", help="check format conformance and authoring quality"
    )
    validate_parser.add_argument("bundle", type=Path, help=BUNDLE_HELP)
    validate_parser.add_argument("--json", action="store_true")
    validate_parser.add_argument(
        "--strict", action="store_true", help="exit 1 when warnings are present"
    )
    validate_parser.add_argument(
        "--now", help="ISO instant used for stale_after checks"
    )
    validate_parser.add_argument("--warn-missing-index", action="store_true")
    validate_parser.set_defaults(func=cmd_validate)

    index_parser = subparsers.add_parser(
        "index", help="generate or check index.md files"
    )
    index_parser.add_argument("bundle", type=Path, help=BUNDLE_HELP)
    index_parser.add_argument("--write", action="store_true")
    index_parser.add_argument(
        "--check", action="store_true", help="exit 1 when index.md files drift"
    )
    index_parser.add_argument("--json", action="store_true")
    index_parser.set_defaults(func=cmd_index)

    list_parser = subparsers.add_parser(
        "list", help="list concepts with trust, freshness, and tags"
    )
    list_parser.add_argument("bundle", type=Path, help=BUNDLE_HELP)
    list_parser.add_argument("--type", dest="concept_type")
    list_parser.add_argument("--tag")
    list_parser.add_argument(
        "--status", choices=["draft", "stable", "deprecated"]
    )
    list_parser.add_argument(
        "--trust", choices=sorted(TRUST_TIERS)
    )
    list_parser.add_argument("--stale", action="store_true")
    list_parser.add_argument("--now")
    list_parser.add_argument("--json", action="store_true")
    list_parser.add_argument("--no-header", action="store_true")
    list_parser.set_defaults(func=cmd_list)

    show_parser = subparsers.add_parser(
        "show", help="print one concept (raw by default, structured with --json)"
    )
    show_parser.add_argument("bundle", type=Path, help=BUNDLE_HELP)
    show_parser.add_argument("concept_id")
    show_parser.add_argument("--json", action="store_true")
    show_parser.add_argument("--now")
    show_parser.set_defaults(func=cmd_show)

    search_parser = subparsers.add_parser(
        "search", help="search titles, tags, descriptions, and bodies"
    )
    search_parser.add_argument("bundle", type=Path, help=BUNDLE_HELP)
    search_parser.add_argument("query")
    search_parser.add_argument("-n", "--limit", type=int, default=10)
    search_parser.add_argument("--json", action="store_true")
    search_parser.add_argument("--now")
    search_parser.set_defaults(func=cmd_search)

    graph_parser = subparsers.add_parser(
        "graph", help="export the concept link graph (JSON or DOT)"
    )
    graph_parser.add_argument("bundle", type=Path, help=BUNDLE_HELP)
    graph_parser.add_argument("--format", choices=["json", "dot"], default="json")
    graph_parser.add_argument("--now")
    graph_parser.set_defaults(func=cmd_graph)

    log_parser = subparsers.add_parser("log", help="append an entry to log.md")
    log_parser.add_argument("bundle", type=Path, help=BUNDLE_HELP)
    log_parser.add_argument("--message", required=True)
    log_parser.add_argument("--kind", default="Update")
    log_parser.add_argument("--date", help="YYYY-MM-DD (default: today UTC)")
    log_parser.add_argument("--file", default="log.md")
    log_parser.set_defaults(func=cmd_log)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except KnowledgeError as exc:
        print(f"knowledge.py: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
