"""Interface en ligne de commande : apigen validate | generate."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

from .descriptor import DescriptorError, load_all
from .targets import TARGETS

HEADER = "# Fichier généré par apigen depuis {source}. Ne pas modifier à la main.\n"


def _cmd_validate(args: argparse.Namespace) -> int:
    descriptors = load_all(Path(args.path))
    for d in descriptors:
        print(f"OK  {d.name}  ({d.path})")
    return 0


def _cmd_generate(args: argparse.Namespace) -> int:
    descriptors = load_all(Path(args.path))
    generate = TARGETS[args.target]
    out_root = Path(args.out) / args.target

    for d in descriptors:
        resources = generate(d.data)
        out_file = out_root / f"{d.name}.yaml"
        out_file.parent.mkdir(parents=True, exist_ok=True)
        body = yaml.safe_dump_all(resources, sort_keys=False, allow_unicode=True)
        out_file.write_text(HEADER.format(source=d.path.as_posix()) + body, "utf-8")
        kinds = ", ".join(r["kind"] for r in resources)
        print(f"OK  {d.name} -> {out_file}  [{kinds}]")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="apigen", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_val = sub.add_parser("validate", help="valide les descripteurs")
    p_val.add_argument("path", help="dossier apis/ ou fichier api.yaml")
    p_val.set_defaults(func=_cmd_validate)

    p_gen = sub.add_parser("generate", help="génère la configuration cible")
    p_gen.add_argument("path", help="dossier apis/ ou fichier api.yaml")
    p_gen.add_argument("--out", default="generated", help="dossier de sortie")
    p_gen.add_argument("--target", default="istio", choices=sorted(TARGETS))
    p_gen.set_defaults(func=_cmd_generate)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (DescriptorError, ValueError) as exc:
        print(f"ERREUR  {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
