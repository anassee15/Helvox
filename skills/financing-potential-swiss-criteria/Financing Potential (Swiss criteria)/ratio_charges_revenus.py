#!/usr/bin/env python3
"""Ratio charges / revenus — critère suisse d'effort.

La charge financière (intérêts annuels = taux × dette, défaut 5 %)
doit rester inférieure ou égale à 1/3 du revenu annuel brut.

Usage :
    python ratio_charges_revenus.py --revenu 96000 --dette 400000 [--taux 0.05]

Sortie : JSON avec le ratio, la conformité et la dette max admissible.
"""
import argparse
import json

SEUIL_EFFORT = 1 / 3


def main() -> None:
    parser = argparse.ArgumentParser(description="Ratio charges / revenus (seuil 1/3).")
    parser.add_argument("--revenu", type=float, required=True, help="Revenu annuel brut en CHF")
    parser.add_argument("--dette", type=float, required=True, help="Dette immobilière envisagée en CHF")
    parser.add_argument("--taux", type=float, default=0.05, help="Taux d'intérêt annuel (défaut 0.05, soit 5 %%)")
    args = parser.parse_args()

    if args.revenu <= 0:
        raise SystemExit("Erreur : --revenu doit être strictement positif.")
    if args.dette < 0:
        raise SystemExit("Erreur : --dette doit être positive ou nulle.")
    if not 0 < args.taux <= 0.5:
        raise SystemExit("Erreur : --taux doit être entre 0 et 0.5.")

    charge_financiere = args.dette * args.taux
    ratio = charge_financiere / args.revenu
    # Charge max admissible = revenu × 1/3 ; dette max = charge max / taux.
    dette_max = (args.revenu * SEUIL_EFFORT) / args.taux

    print(json.dumps({
        "revenu_annuel_chf": args.revenu,
        "dette_chf": args.dette,
        "taux_interet_annuel": args.taux,
        "charge_financiere_annuelle_chf": round(charge_financiere, 2),
        "ratio_charges_revenus": round(ratio, 4),
        "seuil_max_ratio": round(SEUIL_EFFORT, 4),
        "conforme": ratio <= SEUIL_EFFORT,
        "dette_max_effort_chf": float(int(dette_max)),
        "formule": "dette_max = (revenu × 1/3) / taux",
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
