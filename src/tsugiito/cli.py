"""Command-line interface for the precomputed research cards."""

import argparse
from importlib.resources import as_file, files
from pathlib import Path

from .hypothesis_builder import write_cards_to_stdout, write_hypothesis_assets


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tsugiito")
    commands = parser.add_subparsers(dest="command", required=True)

    build = commands.add_parser("build-web", help="Build the static site's card data")
    build.add_argument("--cards", required=True, help="Precomputed cards (.jsonl or .jsonl.gz)")
    build.add_argument("--ontology", "--mp-obo", type=Path, required=True, help="MP ontology (.obo)")
    build.add_argument("--out", type=Path, required=True, help="Site data directory")
    build.add_argument("--relations", help="Relation statements per card (.jsonl or .jsonl.gz)")
    build.add_argument("--uniprot-accessions", help="TSV of gene, mgi, accession, source_species for source links")
    build.add_argument("--directed-audit", help="Audit of the directed cards (notes/directed_audit.json)")

    convert = commands.add_parser("cards", aliases=["hypotheses"],
                              help="Convert and rank precomputed TSV cards to JSONL")
    convert.add_argument("--cards", required=True, help="Gzipped TSV of precomputed cards")
    convert.add_argument("--mp-obo", "--ontology", type=Path, help="MP ontology (bundled by default)")

    args = parser.parse_args(argv)
    if args.command == "build-web":
        write_hypothesis_assets(args.cards, args.out, args.ontology, args.relations, args.uniprot_accessions,
                                args.directed_audit)
    elif args.mp_obo is not None:
        write_cards_to_stdout(args.cards, args.mp_obo)
    else:
        with as_file(files("tsugiito").joinpath("data", "mp.obo")) as ontology:
            write_cards_to_stdout(args.cards, ontology)
