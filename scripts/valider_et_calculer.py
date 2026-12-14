"""Valide le modèle logistique de Valoria et calcule ses KPI.

Contrôles effectués avant tout calcul :

- dimensions : clés uniques, 24 mois continus de janvier 2024 à
  décembre 2025 ;
- intégrité référentielle : chaque clé des faits existe dans sa
  dimension ;
- cohérence des dates et des délais, ligne par ligne : la date
  promise moins la date d'expédition donne le délai promis, la date
  réelle donne le délai réel, et le retard vaut délai réel moins
  délai promis ;
- cohérence des indicateurs : à temps vaut 1 exactement quand le
  retard est nul ou négatif, et conforme (OTIF simplifié) vaut 1
  exactement quand la livraison est à temps et sans incident ;
- bornes : délais et retard plausibles, colis, poids, coût et
  valeur strictement positifs, indicateurs à 0 ou 1.

Si un contrôle échoue, le script s'arrête avec le détail des erreurs
et un code de sortie non nul : on ne publie pas de KPI sur des
données incohérentes. Sinon, il affiche les indicateurs globaux, par
année, par transporteur, par zone et par type d'envoi, ainsi que le
suivi mensuel d'ExpressRoute. Bibliothèque standard uniquement.
"""

import csv
import statistics
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "donnees"


def read_csv(filename):
    with (DATA_DIR / filename).open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def load_model():
    """Charge les cinq tables et convertit les types."""
    months = read_csv("DimMois.csv")
    carriers = read_csv("DimTransporteur.csv")
    zones = read_csv("DimZone.csv")
    shipment_types = read_csv("DimTypeEnvoi.csv")
    facts = read_csv("FaitsLivraisons.csv")

    for row in months:
        for key in ("MoisId", "Annee", "Trimestre", "Mois"):
            row[key] = int(row[key])
        row["DateDebut"] = date.fromisoformat(row["DateDebut"])
    for row in carriers:
        row["TransporteurId"] = int(row["TransporteurId"])
    for row in zones:
        row["ZoneId"] = int(row["ZoneId"])
    for row in shipment_types:
        row["TypeEnvoiId"] = int(row["TypeEnvoiId"])
        row["DelaiPromisBaseJours"] = int(row["DelaiPromisBaseJours"])
    for row in facts:
        for key in ("LivraisonId", "MoisId", "TransporteurId", "ZoneId",
                    "TypeEnvoiId", "DelaiPromisJours", "DelaiReelJours",
                    "RetardJours", "ATemps", "Incident", "Conforme",
                    "NbColis"):
            row[key] = int(row[key])
        for key in ("DateExpedition", "DateLivraisonPromise",
                    "DateLivraisonReelle"):
            row[key] = date.fromisoformat(row[key])
        for key in ("PoidsKg", "CoutTransport", "ValeurMarchandise"):
            row[key] = float(row[key])

    return months, carriers, zones, shipment_types, facts


def validate(months, carriers, zones, shipment_types, facts):
    """Retourne la liste des erreurs trouvées (vide si tout va bien)."""
    errors = []

    month_ids = [row["MoisId"] for row in months]
    if month_ids != list(range(1, 25)):
        errors.append("DimMois : MoisId doit aller de 1 à 24 sans trou")
    if months and (months[0]["AnneeMois"] != "2024-01"
                   or months[-1]["AnneeMois"] != "2025-12"):
        errors.append("DimMois : la période doit couvrir 2024-01 à 2025-12")
    for row in months:
        if row["DateDebut"] != date(row["Annee"], row["Mois"], 1):
            errors.append(f"DimMois {row['MoisId']} : DateDebut incohérente")
        if row["Trimestre"] != (row["Mois"] - 1) // 3 + 1:
            errors.append(f"DimMois {row['MoisId']} : trimestre incohérent")

    for name, rows, key in (
            ("DimTransporteur", carriers, "TransporteurId"),
            ("DimZone", zones, "ZoneId"),
            ("DimTypeEnvoi", shipment_types, "TypeEnvoiId")):
        ids = [row[key] for row in rows]
        if len(ids) != len(set(ids)):
            errors.append(f"{name} : {key} en double")

    month_by_id = {row["MoisId"]: row for row in months}
    carrier_ids = {row["TransporteurId"] for row in carriers}
    zone_ids = {row["ZoneId"] for row in zones}
    type_ids = {row["TypeEnvoiId"] for row in shipment_types}

    delivery_ids = [row["LivraisonId"] for row in facts]
    if len(delivery_ids) != len(set(delivery_ids)):
        errors.append("FaitsLivraisons : LivraisonId en double")

    for row in facts:
        ref = f"Livraison {row['LivraisonId']}"
        if row["MoisId"] not in month_by_id:
            errors.append(f"{ref} : mois inconnu {row['MoisId']}")
            continue
        if row["TransporteurId"] not in carrier_ids:
            errors.append(
                f"{ref} : transporteur inconnu {row['TransporteurId']}")
        if row["ZoneId"] not in zone_ids:
            errors.append(f"{ref} : zone inconnue {row['ZoneId']}")
        if row["TypeEnvoiId"] not in type_ids:
            errors.append(f"{ref} : type d'envoi inconnu "
                          f"{row['TypeEnvoiId']}")

        month = month_by_id[row["MoisId"]]
        shipped = row["DateExpedition"]
        if (shipped.year, shipped.month) != (month["Annee"], month["Mois"]):
            errors.append(f"{ref} : expédition hors du mois de rattachement")
        if (row["DateLivraisonPromise"] - shipped).days \
                != row["DelaiPromisJours"]:
            errors.append(f"{ref} : délai promis incohérent avec les dates")
        if (row["DateLivraisonReelle"] - shipped).days \
                != row["DelaiReelJours"]:
            errors.append(f"{ref} : délai réel incohérent avec les dates")
        if row["RetardJours"] != row["DelaiReelJours"] \
                - row["DelaiPromisJours"]:
            errors.append(f"{ref} : retard différent de réel moins promis")
        if row["ATemps"] != (1 if row["RetardJours"] <= 0 else 0):
            errors.append(f"{ref} : ATemps incohérent avec le retard")
        expected_compliant = 1 if row["ATemps"] and not row["Incident"] else 0
        if row["Conforme"] != expected_compliant:
            errors.append(f"{ref} : Conforme incohérent (OTIF)")
        if not 1 <= row["DelaiPromisJours"] <= 7:
            errors.append(f"{ref} : délai promis hors bornes")
        if not 1 <= row["DelaiReelJours"] <= 15:
            errors.append(f"{ref} : délai réel hors bornes")
        if not -2 <= row["RetardJours"] <= 10:
            errors.append(f"{ref} : retard hors bornes")
        if row["ATemps"] not in (0, 1) or row["Incident"] not in (0, 1) \
                or row["Conforme"] not in (0, 1):
            errors.append(f"{ref} : indicateur différent de 0 ou 1")
        if row["NbColis"] < 1:
            errors.append(f"{ref} : nombre de colis invalide")
        if row["PoidsKg"] <= 0 or row["CoutTransport"] <= 0 \
                or row["ValeurMarchandise"] <= 0:
            errors.append(f"{ref} : poids, coût ou valeur non positif")
        if len(errors) > 50:
            errors.append("... (erreurs tronquées)")
            break

    return errors


def compute_kpis(rows):
    """KPI d'un ensemble de livraisons, en divisions de sommes."""
    count = len(rows)
    parcels = sum(row["NbColis"] for row in rows)
    cost = sum(row["CoutTransport"] for row in rows)
    value = sum(row["ValeurMarchandise"] for row in rows)
    weight = sum(row["PoidsKg"] for row in rows)
    late = [row["RetardJours"] for row in rows if row["RetardJours"] > 0]
    return {
        "livraisons": count,
        "colis": parcels,
        "taux_a_temps": sum(row["ATemps"] for row in rows) / count,
        "taux_conforme": sum(row["Conforme"] for row in rows) / count,
        "taux_incident": sum(row["Incident"] for row in rows) / count,
        "retard_moyen": sum(row["RetardJours"] for row in rows) / count,
        "retard_median": statistics.median(
            [row["RetardJours"] for row in rows]),
        "retard_moyen_retards": (
            sum(late) / len(late) if late else 0.0),
        "delai_promis_moyen": (
            sum(row["DelaiPromisJours"] for row in rows) / count),
        "delai_reel_moyen": (
            sum(row["DelaiReelJours"] for row in rows) / count),
        "cout_total": cost,
        "cout_par_livraison": cost / count,
        "cout_par_colis": cost / parcels,
        "cout_par_kg": cost / weight,
        "valeur_totale": value,
        "valeur_moyenne": value / count,
        "part_cout_valeur": cost / value,
    }


def group_kpis(facts, key_of):
    groups = defaultdict(list)
    for row in facts:
        groups[key_of(row)].append(row)
    return {key: compute_kpis(rows) for key, rows in groups.items()}


def fmt_int(value):
    return f"{value:,.0f}".replace(",", " ")


def fmt_euros(value, decimals=2):
    return f"{value:,.{decimals}f} €".replace(",", " ").replace(".", ",")


def fmt_pct(value, decimals=1):
    return f"{value * 100:.{decimals}f} %".replace(".", ",")


def fmt_days(value, decimals=2):
    return f"{value:.{decimals}f} j".replace(".", ",")


def print_kpi_line(label, kpis):
    print(f"{label:<24} {fmt_int(kpis['livraisons']):>8} livr. | "
          f"à temps {fmt_pct(kpis['taux_a_temps']):>7} | "
          f"OTIF {fmt_pct(kpis['taux_conforme']):>7} | "
          f"incident {fmt_pct(kpis['taux_incident'], 2):>7} | "
          f"retard moy. {fmt_days(kpis['retard_moyen']):>7} | "
          f"coût/livr. {fmt_euros(kpis['cout_par_livraison']):>9} | "
          f"coût total {fmt_euros(kpis['cout_total'], 0):>11}")


def main():
    months, carriers, zones, shipment_types, facts = load_model()
    errors = validate(months, carriers, zones, shipment_types, facts)
    if errors:
        print(f"VALIDATION ÉCHOUÉE : {len(errors)} erreur(s)")
        for error in errors:
            print(f"  - {error}")
        return 1

    print("Validation OK : modèle cohérent "
          f"({fmt_int(len(facts))} livraisons, 24 mois, "
          f"{len(carriers)} transporteurs, {len(zones)} zones, "
          f"{len(shipment_types)} types d'envoi).")
    print()

    month_by_id = {row["MoisId"]: row for row in months}
    carrier_names = {row["TransporteurId"]: row["Transporteur"]
                     for row in carriers}
    zone_names = {row["ZoneId"]: row["Zone"] for row in zones}
    type_names = {row["TypeEnvoiId"]: row["TypeEnvoi"]
                  for row in shipment_types}

    overall = compute_kpis(facts)
    print("=== Vue d'ensemble 2024-2025 ===")
    print_kpi_line("Ensemble", overall)
    print(f"Colis : {fmt_int(overall['colis'])} | "
          f"délai promis moyen {fmt_days(overall['delai_promis_moyen'])} | "
          f"délai réel moyen {fmt_days(overall['delai_reel_moyen'])} | "
          f"retard médian {fmt_days(overall['retard_median'], 0)} | "
          f"retard moyen des retards "
          f"{fmt_days(overall['retard_moyen_retards'])}")
    print(f"Coût par colis {fmt_euros(overall['cout_par_colis'])} | "
          f"coût par kg {fmt_euros(overall['cout_par_kg'])} | "
          f"valeur moyenne {fmt_euros(overall['valeur_moyenne'])} | "
          f"valeur totale {fmt_euros(overall['valeur_totale'], 0)} | "
          f"transport / valeur {fmt_pct(overall['part_cout_valeur'])}")
    print()

    print("=== Par année ===")
    by_year = group_kpis(
        facts, lambda row: month_by_id[row["MoisId"]]["Annee"])
    for year in sorted(by_year):
        print_kpi_line(str(year), by_year[year])
    print()

    print("=== Par transporteur (2024-2025) ===")
    by_carrier = group_kpis(facts, lambda row: row["TransporteurId"])
    for carrier_id in sorted(by_carrier,
                             key=lambda c: -by_carrier[c]["taux_a_temps"]):
        print_kpi_line(carrier_names[carrier_id], by_carrier[carrier_id])
    print()

    print("=== Par transporteur et par année ===")
    by_carrier_year = group_kpis(
        facts,
        lambda row: (row["TransporteurId"],
                     month_by_id[row["MoisId"]]["Annee"]))
    for carrier_id in sorted(carrier_names,
                             key=lambda c: carrier_names[c]):
        for year in (2024, 2025):
            print_kpi_line(f"{carrier_names[carrier_id]} {year}",
                           by_carrier_year[(carrier_id, year)])
    print()

    print("=== Par zone (2024-2025) ===")
    by_zone = group_kpis(facts, lambda row: row["ZoneId"])
    for zone_id in sorted(by_zone, key=lambda z: -by_zone[z]["taux_a_temps"]):
        print_kpi_line(zone_names[zone_id], by_zone[zone_id])
    print()

    print("=== Par type d'envoi (2024-2025) ===")
    by_type = group_kpis(facts, lambda row: row["TypeEnvoiId"])
    for type_id in sorted(by_type):
        print_kpi_line(type_names[type_id], by_type[type_id])
    print()

    print("=== Saisonnalité : mois calendaires cumulés 2024+2025 ===")
    by_calendar_month = group_kpis(
        facts, lambda row: month_by_id[row["MoisId"]]["Mois"])
    month_names = {row["Mois"]: row["NomMois"] for row in months}
    for month in range(1, 13):
        print_kpi_line(month_names[month], by_calendar_month[month])
    print()

    print("=== Suivi mensuel ExpressRoute contre ensemble ===")
    by_month = group_kpis(facts, lambda row: row["MoisId"])
    express = [row for row in facts if row["TransporteurId"] == 3]
    express_by_month = group_kpis(express, lambda row: row["MoisId"])
    for month in months:
        month_id = month["MoisId"]
        print(f"{month['AnneeMois']} | ensemble "
              f"{fmt_int(by_month[month_id]['livraisons']):>6} livr., "
              f"à temps {fmt_pct(by_month[month_id]['taux_a_temps']):>7} | "
              f"ExpressRoute "
              f"{fmt_int(express_by_month[month_id]['livraisons']):>5} "
              f"livr., à temps "
              f"{fmt_pct(express_by_month[month_id]['taux_a_temps']):>7}, "
              f"incident "
              f"{fmt_pct(express_by_month[month_id]['taux_incident'], 2):>7}")
    print()

    quarters = group_kpis(
        facts,
        lambda row: (month_by_id[row["MoisId"]]["Annee"],
                     month_by_id[row["MoisId"]]["Trimestre"]))
    print("=== Par trimestre ===")
    for key in sorted(quarters):
        print_kpi_line(f"{key[0]} T{key[1]}", quarters[key])

    return 0


if __name__ == "__main__":
    sys.exit(main())
