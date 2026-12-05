#!/usr/bin/env python3
"""Avance maximale — critère suisse de garantie.

La dette (avance) ne doit pas dépasser 80 % du prix global du bien,
soit un apport minimum de 20 %.

Usage :
    python avance_maximale.py --prix-global 1200000 [--ltv-max 0.80]

Sortie : JSON avec l'avance maximale et l'apport minimum.
"""
import argparse
import json

LTV_MAX = 0.80


def main() -> None:
    parser = argparse.ArgumentParser(description="Avance maximale (LTV max 80 %).")
    parser.add_argument("--prix-global", type=float, required=True, help="Prix global du bien en CHF")
    parser.add_argument("--ltv-max", type=float, default=LTV_MAX, help="LTV maximal (défaut 0.80)")
    args = parser.parse_args()

    if args.prix_global <= 0:
        raise SystemExit("Erreur : --prix-global doit être strictement positif.")
    if not 0 < args.ltv_max <= 1:
        raise SystemExit("Erreur : --ltv-max doit être entre 0 et 1.")

    avance_max = args.ltv_max * args.prix_global
    apport_min = (1 - args.ltv_max) * args.prix_global

    print(json.dumps({
        "prix_global_chf": args.prix_global,
        "ltv_max": args.ltv_max,
        "avance_maximale_chf": round(avance_max, 2),
        "apport_minimum_chf": round(apport_min, 2),
    }, indent=2))


if __name__ == "__main__":
    main()
