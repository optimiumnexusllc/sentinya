#!/usr/bin/env python3
"""Extrait un tableau taxon<TAB>reads du dossier de sortie de wf-metagenomics.

Le format exact des sorties EPI2ME varie selon les versions : ce script cherche un fichier
d'abondances (*.tsv contenant les colonnes 'tax' et un nombre de lectures) et doit être
ajusté à la version du workflow réellement déployée.
"""
import csv
import pathlib
import sys


def main(out_dir: str) -> int:
    files = sorted(pathlib.Path(out_dir).rglob("*abundance*.tsv"))
    if not files:
        sys.stderr.write("Aucun fichier d'abondance trouvé dans la sortie EPI2ME\n")
        return 1
    with open(files[0], newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh, delimiter="\t")
        tax_col = next((c for c in reader.fieldnames or [] if "tax" in c.lower()), None)
        count_cols = [c for c in reader.fieldnames or [] if c != tax_col]
        for row in reader:
            taxon = (row.get(tax_col) or "").split(";")[-1].strip()
            try:
                reads = sum(int(float(row[c])) for c in count_cols if row.get(c))
            except ValueError:
                continue
            if taxon and reads:
                print(f"{taxon}\t{reads}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
