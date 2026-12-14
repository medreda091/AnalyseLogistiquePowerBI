"""Tests des KPI logistiques, recalculés indépendamment depuis les CSV.

Les valeurs attendues sont celles affichées par
``scripts/valider_et_calculer.py`` ; les écarts volontaires des
données (dégradation d'ExpressRoute, pic de fin d'année, zones
éloignées, point relais) sont vérifiés chiffrés, pas seulement
dans le bon sens.
"""

import csv
import statistics
import unittest
from collections import defaultdict
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "donnees"


def read_csv(filename):
    with (DATA_DIR / filename).open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def load():
    months = {int(row["MoisId"]): row for row in read_csv("DimMois.csv")}
    carriers = {int(row["TransporteurId"]): row["Transporteur"]
                for row in read_csv("DimTransporteur.csv")}
    zones = {int(row["ZoneId"]): row["Zone"]
             for row in read_csv("DimZone.csv")}
    types = {int(row["TypeEnvoiId"]): row["TypeEnvoi"]
             for row in read_csv("DimTypeEnvoi.csv")}
    facts = read_csv("FaitsLivraisons.csv")
    for row in facts:
        for key in ("MoisId", "TransporteurId", "ZoneId", "TypeEnvoiId",
                    "RetardJours", "ATemps", "Incident", "Conforme",
                    "NbColis"):
            row[key] = int(row[key])
        row["CoutTransport"] = float(row["CoutTransport"])
        row["ValeurMarchandise"] = float(row["ValeurMarchandise"])
        row["Annee"] = int(months[row["MoisId"]]["Annee"])
        row["MoisCalendaire"] = int(months[row["MoisId"]]["Mois"])
    return carriers, zones, types, facts


def kpis(rows):
    count = len(rows)
    cost = sum(row["CoutTransport"] for row in rows)
    late = [row["RetardJours"] for row in rows if row["RetardJours"] > 0]
    return {
        "livraisons": count,
        "taux_a_temps": sum(row["ATemps"] for row in rows) / count,
        "taux_otif": sum(row["Conforme"] for row in rows) / count,
        "taux_incident": sum(row["Incident"] for row in rows) / count,
        "retard_moyen": sum(row["RetardJours"] for row in rows) / count,
        "retard_moyen_retards": sum(late) / len(late),
        "cout_total": cost,
        "cout_par_livraison": cost / count,
        "cout_par_colis": cost / sum(row["NbColis"] for row in rows),
    }


class TestKpisGlobaux(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.carriers, cls.zones, cls.types, cls.facts = load()
        cls.overall = kpis(cls.facts)

    def test_kpi_globaux(self):
        self.assertEqual(self.overall["livraisons"], 16783)
        self.assertAlmostEqual(self.overall["taux_a_temps"], 0.918,
                               places=3)
        self.assertAlmostEqual(self.overall["taux_otif"], 0.906,
                               places=3)
        self.assertAlmostEqual(self.overall["taux_incident"], 0.0136,
                               places=4)
        self.assertAlmostEqual(self.overall["cout_par_livraison"],
                               10.14, places=2)
        self.assertAlmostEqual(self.overall["cout_par_colis"], 7.21,
                               places=2)
        self.assertAlmostEqual(self.overall["cout_total"], 170150,
                               delta=5)

    def test_retards(self):
        late = [row for row in self.facts if row["RetardJours"] > 0]
        self.assertEqual(len(late), 1369)
        self.assertAlmostEqual(
            self.overall["retard_moyen_retards"], 2.74, places=2)
        median = statistics.median(
            [row["RetardJours"] for row in self.facts])
        self.assertEqual(median, 0)

    def test_par_annee(self):
        by_year = {year: kpis([row for row in self.facts
                               if row["Annee"] == year])
                   for year in (2024, 2025)}
        self.assertEqual(by_year[2024]["livraisons"], 7917)
        self.assertEqual(by_year[2025]["livraisons"], 8866)
        self.assertAlmostEqual(by_year[2024]["taux_a_temps"], 0.925,
                               places=3)
        self.assertAlmostEqual(by_year[2025]["taux_a_temps"], 0.913,
                               places=3)
        # Le volume progresse d'environ 12 % en 2025.
        growth = by_year[2025]["livraisons"] \
            / by_year[2024]["livraisons"] - 1
        self.assertAlmostEqual(growth, 0.12, places=2)

    def test_sommes_par_transporteur_coherentes(self):
        groups = defaultdict(list)
        for row in self.facts:
            groups[row["TransporteurId"]].append(row)
        self.assertEqual(
            sum(len(rows) for rows in groups.values()),
            self.overall["livraisons"])
        self.assertAlmostEqual(
            sum(kpis(rows)["cout_total"] for rows in groups.values()),
            self.overall["cout_total"], places=2)


class TestEcartsVolontaires(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.carriers, cls.zones, cls.types, cls.facts = load()
        cls.carrier_id = {name: cid for cid, name in cls.carriers.items()}
        cls.zone_id = {name: zid for zid, name in cls.zones.items()}
        cls.type_id = {name: tid for tid, name in cls.types.items()}

    def subset(self, **filters):
        rows = self.facts
        for key, value in filters.items():
            rows = [row for row in rows if row[key] == value]
        return kpis(rows)

    def test_expressroute_se_degrade_en_2025(self):
        express = self.carrier_id["ExpressRoute"]
        k2024 = self.subset(TransporteurId=express, Annee=2024)
        k2025 = self.subset(TransporteurId=express, Annee=2025)
        self.assertAlmostEqual(k2024["taux_a_temps"], 0.947, places=3)
        self.assertAlmostEqual(k2025["taux_a_temps"], 0.874, places=3)
        self.assertGreater(k2025["taux_incident"],
                           k2024["taux_incident"])
        # Ses tarifs ne baissent pas pendant que le service se dégrade.
        self.assertGreater(k2025["cout_par_livraison"],
                           k2024["cout_par_livraison"])

    def test_sans_expressroute_le_service_est_stable(self):
        express = self.carrier_id["ExpressRoute"]
        for year, expected in ((2024, 0.920), (2025, 0.921)):
            rows = [row for row in self.facts
                    if row["TransporteurId"] != express
                    and row["Annee"] == year]
            self.assertAlmostEqual(kpis(rows)["taux_a_temps"], expected,
                                   places=3)

    def test_transrapide_meilleur_hexacolis_moins_cher_moins_fiable(self):
        trans = self.subset(
            TransporteurId=self.carrier_id["TransRapide"])
        hexa = self.subset(TransporteurId=self.carrier_id["HexaColis"])
        self.assertAlmostEqual(trans["taux_a_temps"], 0.949, places=3)
        self.assertAlmostEqual(hexa["taux_a_temps"], 0.874, places=3)
        self.assertLess(hexa["cout_par_livraison"],
                        trans["cout_par_livraison"])
        self.assertGreater(hexa["taux_incident"], trans["taux_incident"])

    def test_zones_eloignees_plus_cheres_et_moins_a_temps(self):
        idf = self.subset(ZoneId=self.zone_id["Île-de-France"])
        sud_ouest = self.subset(ZoneId=self.zone_id["Sud-Ouest"])
        self.assertAlmostEqual(idf["taux_a_temps"], 0.935, places=3)
        self.assertAlmostEqual(sud_ouest["taux_a_temps"], 0.894,
                               places=3)
        self.assertGreater(sud_ouest["cout_par_livraison"],
                           idf["cout_par_livraison"])

    def test_point_relais_moins_cher_et_plus_a_temps(self):
        relais = self.subset(TypeEnvoiId=self.type_id["Point relais"])
        express = self.subset(TypeEnvoiId=self.type_id["Express 24 h"])
        self.assertAlmostEqual(relais["taux_a_temps"], 0.941, places=3)
        self.assertAlmostEqual(relais["cout_par_livraison"], 5.39,
                               places=2)
        self.assertAlmostEqual(express["taux_a_temps"], 0.896, places=3)
        self.assertAlmostEqual(express["cout_par_livraison"], 11.78,
                               places=2)

    def test_livraison_programmee_cheres_et_incidents(self):
        programmee = self.subset(
            TypeEnvoiId=self.type_id["Livraison programmée"])
        self.assertAlmostEqual(programmee["cout_par_livraison"], 34.22,
                               places=2)
        self.assertAlmostEqual(programmee["taux_incident"], 0.0279,
                               places=4)
        # 8 % des livraisons, plus du quart du coût de transport.
        share = programmee["livraisons"] / len(self.facts)
        self.assertAlmostEqual(share, 0.081, places=3)
        total_cost = sum(row["CoutTransport"] for row in self.facts)
        self.assertAlmostEqual(
            programmee["cout_total"] / total_cost, 0.274, places=3)

    def test_pic_novembre_decembre_degrade_le_service(self):
        peak = kpis([row for row in self.facts
                     if row["MoisCalendaire"] in (11, 12)])
        rest = kpis([row for row in self.facts
                     if row["MoisCalendaire"] not in (11, 12)])
        self.assertEqual(peak["livraisons"], 3877)
        self.assertAlmostEqual(peak["taux_a_temps"], 0.893, places=3)
        self.assertAlmostEqual(rest["taux_a_temps"], 0.926, places=3)


if __name__ == "__main__":
    unittest.main()
