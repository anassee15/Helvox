---
name: Financing Potential (Swiss criteria)
description: 'Computes the maximum admissible debt (financing potential) for a property under Swiss criteria: annual debt service at 5 % of the debt must stay ≤ 1/3 of annual income, and the advance cannot exceed 80 % of the total price (20 % minimum down payment). Returns max debt, minimum down payment and final financing potential. Use for first-time purchase, home upgrade, refinancing or investment property.'
---

# Financing Potential — Swiss criteria

## Goal
Estimate the financing potential (maximum admissible debt) of a property under two Swiss criteria: solvency (effort) and collateral (LTV). Optionally give the full bank view (amortisation, maintenance, hard equity, transfer duty).

## Data to collect
- Annual gross income in CHF (if a monthly income is given, multiply by 12).
- Total property price in CHF (for solar panels / renovation / extension on an owned property: the current property value).
- Intended debt in CHF, if the user provides one (for solar panels / renovation / extension: current mortgage + cost of the works).
- Annual interest rate: 5 % (0.05) by default; use another rate only if the user gives one and say so.
Ask for missing figures in one question. Never compute with a missing income or price.

## Procedure (base method, always)
1. Debt-service ratio — script `ratio_charges_revenus.py` :
   `python ratio_charges_revenus.py --revenu <revenu_annuel> --dette <dette> [--taux 0.05]`
   - Annual debt service = debt × rate (default 5 %).
   - The debt-service / income ratio must be ≤ 1/3.
   - The script also returns `dette_max_effort_chf` = (income × 1/3) / rate.
   - Without a known debt, use a reference debt (e.g. the max advance from step 2) or present the max debt directly.
2. Maximum advance — script `avance_maximale.py` :
   `python avance_maximale.py --prix-global <prix> [--ltv-max 0.80]`
   - Max advance = 80 % of the total price; minimum down payment = 20 % of the price.
3. **Financing potential = min(dette_max_effort_chf, avance_maximale_chf).** Identify the binding constraint (effort or collateral).
4. If a debt is provided: compare it to the potential; if exceeded, give the amount to reduce.
   - Solar / renovation / extension case: additional capacity = financing potential − current mortgage (never below 0); the works are fundable if their cost ≤ this capacity.

## Full bank view (when the user asks for a realistic or complete view, for any purchase, and for a project with an extension)
Script `cout_complet.py`:
`python cout_complet.py --revenu <revenu> --valeur <valeur> [--dette <dette>] [--achat]`
- Theoretical charges = 5 % interest + amortisation of the second rank (debt above 2/3 of the value, over 15 years) + 1 % maintenance; they must stay ≤ 1/3 of income. This is stricter than the base method: present it as the view most banks apply, and say which figure comes from which method.
- `--achat`: adds required equity, the 10 % minimum of hard equity (not from the 2nd pillar) and the Vaud transfer duty (3.3 % by default; notary fees not included).
- Output: `value`, `inputs`, `formula`, `source`, `details`. Quote the formula and source with the figures.

## Visual rendering — "Zones de financement" app
- Once annual income, total price (and any intended debt) are collected, open the app: `open_app(name="Zones de financement", args="--revenu <revenu> --prix <prix> --dette <dette>")`.
- Omit `--dette` and its value if no debt is known. The app only accepts `--revenu`, `--prix`, `--dette` (rate fixed at 5 %).

## Related skills in other roles
- **What may be built** before financing an extension, raising or roof conversion: skill "Lausanne RPGA" or "Plot development feasibility (CH)" (role "Land Development Feasibility").
- **Solar PV:** skill "Swiss Solar Potential" (role "Solar Advisor") for roof suitability; it gives no cost figures, so the installation cost comes from the user or an installer's quote.
Learn them with `learn(path="/<skill name>")` when the question covers those topics too.

## Rules and guardrails
- Currency: CHF; period: annual.
- Every figure comes from a script result. Never round a maximum amount up; when in doubt, round down to the next lower franc.
- Do not guarantee loan approval: indicative result, not a substitute for a bank's analysis.
- Flag any inconsistency (income 0, price 0, rate out of range).