#!/usr/bin/env python3
"""Coût complet d'un financement immobilier — vue bancaire suisse usuelle.

Complète les deux scripts de base (intérêt 5 % seul, 80 % de la valeur) par la
méthode que la plupart des banques suisses appliquent pour la tenue des charges :

  charges théoriques annuelles = intérêt théorique (5 % de la dette)
                               + amortissement du 2e rang (part de la dette
                                 au-delà de 2/3 de la valeur, sur 15 ans)
                               + frais d'entretien (1 % de la valeur)
  charges théoriques ≤ 1/3 du revenu annuel brut

et, pour un achat, les fonds propres « durs » (10 % hors 2e pilier) et les
droits de mutation vaudois (3,3 % : 2,2 % canton + jusqu'à 1,1 % commune).

Usage :
    python cout_complet.py --revenu 150000 --valeur 1000000 [--dette 700000]
                           [--achat] [--taux 0.05] [--entretien 0.01]
                           [--annees-amortissement 15] [--droits-mutation 0.033]

Sans --dette, le script calcule la dette maximale admissible.
Sortie : JSON {value, inputs, formula, source, details}. Indicatif seulement.
"""
import argparse
import json
import math

SEUIL = 1 / 3
LTV_MAX = 0.80
PREMIER_RANG = 2 / 3
FONDS_PROPRES_DURS = 0.10

SOURCE = (
    "Pratique bancaire suisse usuelle (directives ASB sur les exigences minimales "
    "pour les financements hypothécaires : 10 % de fonds propres hors 2e pilier, "
    "amortissement à 2/3 de la valeur en 15 ans au plus) ; taux théorique 5 % et "
    "entretien 1 % = hypothèses usuelles des banques ; droits de mutation VD : "
    "loi vaudoise concernant le droit de mutation (2,2 %) + part communale "
    "(jusqu'à 1,1 %, Lausanne). Indicatif, ne remplace pas l'analyse d'une banque."
)


def charges(dette: float, valeur: float, a: argparse.Namespace) -> dict:
    interet = dette * a.taux
    second_rang = max(0.0, dette - PREMIER_RANG * valeur)
    amortissement = second_rang / a.annees_amortissement
    entretien = valeur * a.entretien
    total = interet + amortissement + entretien
    return {
        "interet_theorique_chf": round(interet, 2),
        "dette_second_rang_chf": round(second_rang, 2),
        "amortissement_annuel_chf": round(amortissement, 2),
        "entretien_annuel_chf": round(entretien, 2),
        "charges_theoriques_annuelles_chf": round(total, 2),
        "ratio_charges_revenu": round(total / a.revenu, 4),
        "conforme_tiers": total <= a.revenu * SEUIL + 1e-6,
    }


def dette_max_effort(valeur: float, a: argparse.Namespace) -> float:
    budget = a.revenu * SEUIL - valeur * a.entretien
    if budget <= 0:
        return 0.0
    d = budget / a.taux  # sans 2e rang
    seuil_rang = PREMIER_RANG * valeur
    if d <= seuil_rang:
        return d
    # taux·D + (D − 2V/3)/n = budget  →  D = (budget + 2V/3/n) / (taux + 1/n)
    n = a.annees_amortissement
    return (budget + seuil_rang / n) / (a.taux + 1 / n)


def main() -> None:
    p = argparse.ArgumentParser(description="Coût complet d'un financement (vue bancaire suisse).")
    p.add_argument("--revenu", type=float, required=True, help="Revenu annuel brut du ménage, CHF")
    p.add_argument("--valeur", type=float, required=True, help="Prix d'achat ou valeur du bien (après travaux si applicable), CHF")
    p.add_argument("--dette", type=float, help="Dette hypothécaire totale envisagée, CHF (sinon : dette max)")
    p.add_argument("--achat", action="store_true", help="Achat : ajoute fonds propres durs et droits de mutation")
    p.add_argument("--taux", type=float, default=0.05, help="Taux théorique (défaut 0.05)")
    p.add_argument("--entretien", type=float, default=0.01, help="Frais d'entretien en part de la valeur (défaut 0.01)")
    p.add_argument("--annees-amortissement", type=float, default=15, help="Durée d'amortissement du 2e rang (défaut 15)")
    p.add_argument("--droits-mutation", type=float, default=0.033, help="Droits de mutation VD (défaut 0.033)")
    a = p.parse_args()

    if a.revenu <= 0 or a.valeur <= 0:
        raise SystemExit("Erreur : --revenu et --valeur doivent être strictement positifs.")
    if a.dette is not None and a.dette < 0:
        raise SystemExit("Erreur : --dette doit être positive ou nulle.")
    if not 0 < a.taux <= 0.5 or not 0 <= a.entretien <= 0.1 or a.annees_amortissement <= 0:
        raise SystemExit("Erreur : paramètre hors plage (taux, entretien ou durée).")

    d_effort = math.floor(dette_max_effort(a.valeur, a))
    d_ltv = math.floor(LTV_MAX * a.valeur)
    potentiel = min(d_effort, d_ltv)
    contrainte = "revenu (charges ≤ 1/3)" if d_effort < d_ltv else "garantie (80 % de la valeur)"

    details = {
        "dette_max_effort_chf": d_effort,
        "dette_max_garantie_chf": d_ltv,
        "potentiel_financement_chf": potentiel,
        "contrainte_determinante": contrainte,
        "charges_au_potentiel": charges(potentiel, a.valeur, a),
    }
    dette_ref = potentiel
    if a.dette is not None:
        dette_ref = a.dette
        details["charges_dette_envisagee"] = charges(a.dette, a.valeur, a)
        details["dette_envisagee_financable"] = a.dette <= potentiel
        details["depassement_chf"] = max(0, math.ceil(a.dette - potentiel))

    if a.achat:
        fp_total = max(0.0, a.valeur - dette_ref)
        details["achat"] = {
            "fonds_propres_requis_chf": math.ceil(fp_total),
            "dont_fonds_propres_durs_min_chf": math.ceil(FONDS_PROPRES_DURS * a.valeur),
            "droits_mutation_chf": math.ceil(a.droits_mutation * a.valeur),
            "liquidites_totales_chf": math.ceil(fp_total + a.droits_mutation * a.valeur),
            "note": "Frais de notaire et de registre foncier non inclus. Les droits de mutation ne sont pas finançables par l'hypothèque.",
        }

    print(json.dumps({
        "value": {"potentiel_financement_chf": potentiel, "contrainte_determinante": contrainte},
        "inputs": {"revenu": a.revenu, "valeur": a.valeur, "dette": a.dette, "achat": a.achat,
                   "taux": a.taux, "entretien": a.entretien,
                   "annees_amortissement": a.annees_amortissement, "droits_mutation": a.droits_mutation},
        "formula": ("charges = taux×D + max(0, D − 2/3·V)/n + entretien×V ≤ revenu/3 ; "
                    "D ≤ 80 % V ; potentiel = min(D_effort, D_garantie) ; arrondi à la baisse"),
        "source": SOURCE,
        "details": details,
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
