"""Génère l'aperçu visuel des indicateurs logistiques de Valoria.

Quatre graphiques à partir des mêmes CSV que le modèle Power BI :
volume mensuel et taux de livraison à temps, taux à temps par
transporteur en 2024 et 2025, coût moyen par livraison selon le
type d'envoi, et dégradation mensuelle d'ExpressRoute en 2025.

C'est un aperçu produit en Python avec matplotlib, pour illustrer
les résultats dans le README : ce n'est pas une capture Power BI.
Le rapport Power BI se construit dans Power BI Desktop avec les
assets du dossier ``powerbi/``.
"""

import csv
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "donnees"
OUTPUT = BASE_DIR / "apercu" / "apercu_indicateurs.png"

TEAL = "#0f766e"
TEAL_LIGHT = "#5fb3ab"
ORANGE = "#d97706"
RED = "#b91c1c"
GREY = "#6b7280"


def read_csv(filename):
    with (DATA_DIR / filename).open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def load():
    months = read_csv("DimMois.csv")
    carriers = {int(row["TransporteurId"]): row["Transporteur"]
                for row in read_csv("DimTransporteur.csv")}
    types = {int(row["TypeEnvoiId"]): row["TypeEnvoi"]
             for row in read_csv("DimTypeEnvoi.csv")}
    facts = read_csv("FaitsLivraisons.csv")
    for row in facts:
        for key in ("MoisId", "TransporteurId", "TypeEnvoiId",
                    "ATemps", "NbColis"):
            row[key] = int(row[key])
        row["CoutTransport"] = float(row["CoutTransport"])
    labels = [row["AnneeMois"] for row in months]
    years = {int(row["MoisId"]): int(row["Annee"]) for row in months}
    return labels, years, carriers, types, facts


def on_time_rate(rows):
    return 100 * sum(row["ATemps"] for row in rows) / len(rows)


def main():
    labels, years, carriers, types, facts = load()

    by_month = defaultdict(list)
    by_carrier_year = defaultdict(list)
    by_type = defaultdict(list)
    express_by_month = defaultdict(list)
    for row in facts:
        by_month[row["MoisId"]].append(row)
        by_carrier_year[(row["TransporteurId"],
                         years[row["MoisId"]])].append(row)
        by_type[row["TypeEnvoiId"]].append(row)
        if row["TransporteurId"] == 3:
            express_by_month[row["MoisId"]].append(row)

    month_ids = list(range(1, 25))
    volumes = [len(by_month[month_id]) for month_id in month_ids]
    monthly_rates = [on_time_rate(by_month[month_id])
                     for month_id in month_ids]
    express_rates = [on_time_rate(express_by_month[month_id])
                     for month_id in month_ids]

    fig, axes = plt.subplots(2, 2, figsize=(13, 8))
    fig.suptitle("Valoria — indicateurs logistiques 2024-2025 "
                 "(aperçu Python)", fontsize=14, fontweight="bold")

    # Volume mensuel et taux de livraison à temps.
    ax = axes[0][0]
    ax.bar(month_ids, volumes, color=TEAL_LIGHT, label="Livraisons")
    ax.set_ylabel("Livraisons par mois")
    ax.set_xticks(month_ids[::2])
    ax.set_xticklabels([labels[i] for i in range(0, 24, 2)],
                       rotation=45, ha="right", fontsize=8)
    ax2 = ax.twinx()
    ax2.plot(month_ids, monthly_rates, color=RED, marker="o",
             markersize=3, label="Taux à temps (%)")
    ax2.set_ylabel("Taux à temps (%)")
    ax2.set_ylim(82, 100)
    ax.set_title("Volume mensuel et taux de livraison à temps")

    # Taux à temps par transporteur, 2024 contre 2025.
    ax = axes[0][1]
    carrier_ids = sorted(carriers,
                         key=lambda c: -on_time_rate(
                             by_carrier_year[(c, 2024)]))
    positions = range(len(carrier_ids))
    rates_2024 = [on_time_rate(by_carrier_year[(c, 2024)])
                  for c in carrier_ids]
    rates_2025 = [on_time_rate(by_carrier_year[(c, 2025)])
                  for c in carrier_ids]
    ax.bar([p - 0.2 for p in positions], rates_2024, width=0.4,
           color=TEAL, label="2024")
    ax.bar([p + 0.2 for p in positions], rates_2025, width=0.4,
           color=ORANGE, label="2025")
    ax.set_xticks(list(positions))
    ax.set_xticklabels([carriers[c] for c in carrier_ids],
                       rotation=30, ha="right", fontsize=8)
    ax.set_ylim(80, 100)
    ax.set_ylabel("Taux à temps (%)")
    ax.set_title("Taux à temps par transporteur")
    ax.legend()

    # Coût moyen par livraison selon le type d'envoi.
    ax = axes[1][0]
    type_ids = sorted(types)
    costs = [sum(row["CoutTransport"] for row in by_type[t])
             / len(by_type[t]) for t in type_ids]
    ax.bar([types[t] for t in type_ids], costs, color=TEAL)
    for index, cost in enumerate(costs):
        ax.text(index, cost + 0.6, f"{cost:.2f} €".replace(".", ","),
                ha="center", fontsize=9)
    ax.set_ylabel("Coût moyen par livraison (€)")
    ax.set_title("Coût par livraison selon le type d'envoi")
    plt.setp(ax.get_xticklabels(), rotation=20, ha="right", fontsize=8)

    # Dégradation d'ExpressRoute face à l'ensemble.
    ax = axes[1][1]
    ax.plot(month_ids, monthly_rates, color=GREY, marker="o",
            markersize=3, label="Ensemble")
    ax.plot(month_ids, express_rates, color=RED, marker="o",
            markersize=3, label="ExpressRoute")
    ax.axvline(12.5, color=GREY, linestyle="--", linewidth=1)
    ax.set_xticks(month_ids[::2])
    ax.set_xticklabels([labels[i] for i in range(0, 24, 2)],
                       rotation=45, ha="right", fontsize=8)
    ax.set_ylabel("Taux à temps (%)")
    ax.set_ylim(75, 100)
    ax.set_title("ExpressRoute se dégrade en 2025")
    ax.legend()

    fig.tight_layout(rect=[0, 0, 1, 0.96])
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUTPUT, dpi=150)
    print(f"Aperçu écrit dans {OUTPUT}")


if __name__ == "__main__":
    main()
