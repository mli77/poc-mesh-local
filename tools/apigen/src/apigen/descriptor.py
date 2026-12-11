"""Chargement et validation des descripteurs ApiExposure."""

from __future__ import annotations

import json
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

import yaml
from jsonschema import Draft7Validator

DESCRIPTOR_FILENAME = "api.yaml"


class DescriptorError(Exception):
    """Descripteur illisible ou non conforme au schéma."""


@dataclass(frozen=True)
class Descriptor:
    path: Path
    data: dict

    @property
    def name(self) -> str:
        return self.data["metadata"]["name"]


def _validator() -> Draft7Validator:
    raw = resources.files("apigen").joinpath("schema/api-exposure.schema.json").read_text("utf-8")
    return Draft7Validator(json.loads(raw))


def load(path: Path) -> Descriptor:
    try:
        data = yaml.safe_load(path.read_text("utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise DescriptorError(f"{path}: lecture impossible ({exc})") from exc

    errors = sorted(_validator().iter_errors(data), key=lambda e: list(e.absolute_path))
    if errors:
        lines = [f"{path}: descripteur invalide"]
        for err in errors:
            where = "/".join(str(p) for p in err.absolute_path) or "(racine)"
            lines.append(f"  - {where} : {err.message}")
        raise DescriptorError("\n".join(lines))

    openapi = data["spec"].get("openapi")
    if openapi and not (path.parent / openapi).is_file():
        raise DescriptorError(f"{path}: spec OpenAPI introuvable ({openapi})")

    return Descriptor(path=path, data=data)


def discover(root: Path) -> list[Path]:
    """Trouve les descripteurs : root/api.yaml ou root/*/api.yaml."""
    if root.is_file():
        return [root]
    return sorted(root.glob(f"*/{DESCRIPTOR_FILENAME}")) + sorted(root.glob(DESCRIPTOR_FILENAME))


def load_all(root: Path) -> list[Descriptor]:
    paths = discover(root)
    if not paths:
        raise DescriptorError(f"{root}: aucun descripteur {DESCRIPTOR_FILENAME} trouvé")

    descriptors, failures = [], []
    for p in paths:
        try:
            descriptors.append(load(p))
        except DescriptorError as exc:
            failures.append(str(exc))
    if failures:
        raise DescriptorError("\n".join(failures))

    names = [d.name for d in descriptors]
    duplicates = sorted({n for n in names if names.count(n) > 1})
    if duplicates:
        raise DescriptorError(f"noms d'API en double : {', '.join(duplicates)}")
    return descriptors
