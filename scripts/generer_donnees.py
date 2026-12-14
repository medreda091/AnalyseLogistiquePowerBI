"""Génère les données logistiques de Valoria, de façon déterministe.

Modèle en étoile pour le pilotage des livraisons d'un distributeur
e-commerce fictif (articles pour la maison et le jardin) :

- ``FaitsLivraisons`` au grain « une livraison » : dates d'expédition,
  de livraison promise et de livraison réelle, délais promis et réel,
  retard, livraison à temps, incident (avarie, perte ou colis
  endommagé), nombre de colis, poids, coût de transport et valeur de
  la marchandise. Le mois de rattachement est celui de l'expédition.
- Quatre dimensions : ``DimMois`` (24 mois, 2024 et 2025),
  ``DimTransporteur`` (6 transporteurs), ``DimZone`` (7 zones de
  livraison) et ``DimTypeEnvoi`` (4 types d'envoi).

Chaque livraison est tirée selon les parts de marché des
transporteurs, des zones et des types d'envoi. Le délai promis dépend
du type d'envoi et de l'éloignement de la zone. La probabilité
d'arriver à temps dépend du transporteur, de la zone, du type
d'envoi et de la congestion de fin d'année ; en cas de retard, son
ampleur suit une distribution décroissante (la plupart des retards
font un ou deux jours).

Les données sont fictives, avec une saisonnalité marquée (creux
d'août, rentrée de septembre, pic de novembre-décembre) et quelques
écarts volontaires à interpréter :

- ExpressRoute, très bon en 2024, se dégrade tout au long de 2025 :
  taux de livraison à temps en baisse, incidents en hausse, alors
  que ses tarifs ne baissent pas ;
- HexaColis est le moins cher mais aussi le moins fiable ;
- les zones éloignées cumulent délais promis plus longs, retards
  plus fréquents et coûts plus élevés ;
- le pic de novembre-décembre dégrade le taux de service de tout
  le monde, congestion oblige.

La graine fixe garantit que deux exécutions produisent les mêmes
CSV. Bibliothèque standard uniquement.
"""

import calendar
import csv
import random
from datetime import date, timedelta
from pathlib import Path

# Graine fixe : la génération est reproductible à l'identique.
SEED = 20261214

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "donnees"

MONTH_NAMES = [
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
]

# Saisonnalité des volumes, par mois calendaire : creux d'été,
# rentrée, puis pic des fêtes de fin d'année.
SEASONALITY = {
    1: 0.92, 2: 0.88, 3: 1.00, 4: 1.02, 5: 1.05, 6: 1.00,
    7: 0.90, 8: 0.82, 9: 1.08, 10: 1.15, 11: 1.40, 12: 1.55,
}

# Volume mensuel de base en 2024, avant saisonnalité. En 2025,
# l'activité progresse de 12 %.
BASE_MONTHLY_VOLUME = 620
GROWTH_2025 = 1.12

# Effet de la congestion de fin d'année sur la probabilité
# d'arriver à temps.
PEAK_PENALTY = {11: 0.02, 12: 0.03}

# Transporteurs : part de marché, probabilité d'arriver à temps en
# 2024, probabilité d'incident, facteur tarifaire (1 = tarif moyen).
# ExpressRoute se dégrade en 2025 : sa probabilité d'arriver à temps
# glisse de sa valeur 2024 vers 0,82 en décembre 2025, et son taux
# d'incident double sur la même période.
CARRIERS = [
    # id, transporteur, segment, part, à temps 2024, incident, tarif
    (1, "TransRapide", "Express", 0.22, 0.960, 0.008, 1.20),
    (2, "ColisNord", "Standard", 0.20, 0.940, 0.011, 1.00),
    (3, "ExpressRoute", "Express", 0.18, 0.955, 0.009, 1.15),
    (4, "FretSud", "Standard", 0.15, 0.910, 0.015, 0.95),
    (5, "LivraisonPlus", "Point relais", 0.14, 0.930, 0.010, 0.90),
    (6, "HexaColis", "Économique", 0.11, 0.890, 0.020, 0.85),
]
DEGRADING_CARRIER_ID = 3
DEGRADED_ON_TIME = 0.820
DEGRADED_INCIDENT_FACTOR = 2.2

# Zones de livraison : part des volumes, éloignement, jours promis
# supplémentaires, effet sur la probabilité d'arriver à temps et
# facteur de coût de transport.
ZONES = [
    # id, zone, éloignement, part, jours en plus, effet à temps, coût
    (1, "Île-de-France", "Proche", 0.24, 0, 0.010, 0.95),
    (2, "Nord", "Proche", 0.13, 0, 0.005, 1.00),
    (3, "Centre", "Intermédiaire", 0.11, 0, 0.000, 1.00),
    (4, "Ouest", "Intermédiaire", 0.14, 1, -0.010, 1.05),
    (5, "Est", "Intermédiaire", 0.13, 1, -0.010, 1.05),
    (6, "Sud-Est", "Éloignée", 0.13, 1, -0.025, 1.12),
    (7, "Sud-Ouest", "Éloignée", 0.12, 1, -0.030, 1.15),
]

# Types d'envoi : part des volumes, délai promis de base en jours,
# effet sur la probabilité d'arriver à temps (la promesse express
# est la plus tendue), tarif de base en euros, poids moyen par colis
# et valeur moyenne de la marchandise.
SHIPMENT_TYPES = [
    # id, type, part, délai promis, effet à temps, tarif, poids, valeur
    (1, "Standard domicile", 0.52, 3, 0.000, 5.90, 2.4, 74),
    (2, "Express 24 h", 0.18, 1, -0.020, 9.90, 1.6, 96),
    (3, "Point relais", 0.22, 4, 0.020, 3.90, 1.9, 58),
    (4, "Livraison programmée", 0.08, 5, -0.010, 24.00, 14.0, 340),
]

# Ampleur des retards, en jours, quand la livraison est en retard :
# la plupart font un ou deux jours, les gros retards sont rares.
DELAY_DAYS = [1, 1, 1, 2, 2, 2, 3, 3, 4, 5, 6]

# Revalorisation tarifaire moyenne des transporteurs en 2025.
PRICE_INCREASE_2025 = 1.03


def write_csv(filename, fieldnames, rows):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with (DATA_DIR / filename).open(
            "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def build_months():
    rows = []
    month_id = 0
    for year in (2024, 2025):
        for month in range(1, 13):
            month_id += 1
            rows.append({
                "MoisId": month_id,
                "DateDebut": date(year, month, 1).isoformat(),
                "Annee": year,
                "Trimestre": (month - 1) // 3 + 1,
                "Mois": month,
                "NomMois": MONTH_NAMES[month - 1],
                "AnneeMois": f"{year}-{month:02d}",
            })
    return rows


def build_carriers():
    return [{
        "TransporteurId": carrier_id,
        "Transporteur": name,
        "Segment": segment,
    } for carrier_id, name, segment, *_ in CARRIERS]


def build_zones():
    return [{
        "ZoneId": zone_id,
        "Zone": name,
        "Eloignement": distance,
    } for zone_id, name, distance, *_ in ZONES]


def build_shipment_types():
    return [{
        "TypeEnvoiId": type_id,
        "TypeEnvoi": name,
        "DelaiPromisBaseJours": promised,
    } for type_id, name, _, promised, *_ in SHIPMENT_TYPES]


def carrier_performance(carrier, year, month):
    """Probabilités d'arriver à temps et d'incident du transporteur.

    ExpressRoute se dégrade progressivement sur 2025 : l'écart se
    creuse mois après mois, ce qui donne un signal lisible en
    courbe mensuelle plutôt qu'une rupture brutale.
    """
    carrier_id, _, _, _, on_time, incident, _ = carrier
    if carrier_id == DEGRADING_CARRIER_ID and year == 2025:
        progress = month / 12
        on_time = on_time + (DEGRADED_ON_TIME - on_time) * progress
        incident = incident * (
            1 + (DEGRADED_INCIDENT_FACTOR - 1) * progress)
    return on_time, incident


def build_deliveries(rng):
    rows = []
    delivery_id = 0
    carrier_weights = [carrier[3] for carrier in CARRIERS]
    zone_weights = [zone[3] for zone in ZONES]
    type_weights = [shipment[2] for shipment in SHIPMENT_TYPES]

    for year in (2024, 2025):
        for month in range(1, 13):
            month_id = (year - 2024) * 12 + month
            volume = BASE_MONTHLY_VOLUME * SEASONALITY[month]
            if year == 2025:
                volume *= GROWTH_2025
            count = round(volume)
            days_in_month = calendar.monthrange(year, month)[1]

            for _ in range(count):
                delivery_id += 1
                carrier = rng.choices(CARRIERS, carrier_weights)[0]
                zone = rng.choices(ZONES, zone_weights)[0]
                shipment = rng.choices(SHIPMENT_TYPES, type_weights)[0]

                shipped = date(year, month,
                               rng.randint(1, days_in_month))
                promised_days = shipment[3] + zone[4]

                on_time_prob, incident_prob = carrier_performance(
                    carrier, year, month)
                on_time_prob += zone[5] + shipment[4]
                on_time_prob -= PEAK_PENALTY.get(month, 0.0)
                on_time_prob = min(0.99, max(0.50, on_time_prob))

                if rng.random() < on_time_prob:
                    # À temps : le jour promis, parfois la veille,
                    # sans jamais livrer avant le lendemain de
                    # l'expédition.
                    delay = rng.choice([-1, 0, 0, 0])
                    delay = max(delay, 1 - promised_days)
                else:
                    delay = rng.choice(DELAY_DAYS)
                actual_days = promised_days + delay
                on_time = 1 if delay <= 0 else 0

                # Les gros colis programmés s'abîment plus souvent.
                incident_probability = incident_prob
                if shipment[0] == 4:
                    incident_probability *= 1.8
                incident = 1 if rng.random() < incident_probability else 0
                # OTIF simplifié : à temps et sans incident.
                compliant = 1 if on_time and not incident else 0

                parcels = rng.choices([1, 2, 3, 4],
                                      weights=[0.72, 0.19, 0.06, 0.03])[0]
                weight = round(
                    parcels * shipment[6] * rng.uniform(0.45, 1.8), 2)
                value = round(
                    shipment[7] * parcels ** 0.6
                    * rng.uniform(0.35, 2.1), 2)

                cost = shipment[5] * zone[6] * carrier[6]
                cost += 0.35 * max(weight - 2, 0)
                cost += 1.80 * (parcels - 1)
                cost *= rng.uniform(0.94, 1.06)
                if year == 2025:
                    cost *= PRICE_INCREASE_2025
                cost = round(cost, 2)

                rows.append({
                    "LivraisonId": delivery_id,
                    "MoisId": month_id,
                    "DateExpedition": shipped.isoformat(),
                    "DateLivraisonPromise": (
                        shipped + timedelta(days=promised_days)
                    ).isoformat(),
                    "DateLivraisonReelle": (
                        shipped + timedelta(days=actual_days)
                    ).isoformat(),
                    "TransporteurId": carrier[0],
                    "ZoneId": zone[0],
                    "TypeEnvoiId": shipment[0],
                    "DelaiPromisJours": promised_days,
                    "DelaiReelJours": actual_days,
                    "RetardJours": delay,
                    "ATemps": on_time,
                    "Incident": incident,
                    "Conforme": compliant,
                    "NbColis": parcels,
                    "PoidsKg": f"{weight:.2f}",
                    "CoutTransport": f"{cost:.2f}",
                    "ValeurMarchandise": f"{value:.2f}",
                })
    return rows


def main():
    rng = random.Random(SEED)
    months = build_months()
    carriers = build_carriers()
    zones = build_zones()
    shipment_types = build_shipment_types()
    deliveries = build_deliveries(rng)

    write_csv("DimMois.csv",
              ["MoisId", "DateDebut", "Annee", "Trimestre", "Mois",
               "NomMois", "AnneeMois"], months)
    write_csv("DimTransporteur.csv",
              ["TransporteurId", "Transporteur", "Segment"], carriers)
    write_csv("DimZone.csv", ["ZoneId", "Zone", "Eloignement"], zones)
    write_csv("DimTypeEnvoi.csv",
              ["TypeEnvoiId", "TypeEnvoi", "DelaiPromisBaseJours"],
              shipment_types)
    write_csv("FaitsLivraisons.csv",
              ["LivraisonId", "MoisId", "DateExpedition",
               "DateLivraisonPromise", "DateLivraisonReelle",
               "TransporteurId", "ZoneId", "TypeEnvoiId",
               "DelaiPromisJours", "DelaiReelJours", "RetardJours",
               "ATemps", "Incident", "Conforme", "NbColis", "PoidsKg",
               "CoutTransport", "ValeurMarchandise"], deliveries)

    print(f"DimMois : {len(months)} lignes")
    print(f"DimTransporteur : {len(carriers)} lignes")
    print(f"DimZone : {len(zones)} lignes")
    print(f"DimTypeEnvoi : {len(shipment_types)} lignes")
    print(f"FaitsLivraisons : {len(deliveries)} lignes")


if __name__ == "__main__":
    main()
