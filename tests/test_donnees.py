"""Tests d'intégrité du modèle logistique : grain, clés, cohérences.

Les CSV sont relus directement, sans passer par les scripts du
projet, pour contrôler les données livrées telles quelles.
"""

import csv
import hashlib
import importlib.util
import unittest
from datetime import date
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "donnees"


def read_csv(filename):
    with (DATA_DIR / filename).open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def load_facts():
    facts = read_csv("FaitsLivraisons.csv")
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
    return facts


class TestDimensions(unittest.TestCase):
    def test_dim_mois_24_mois_continus(self):
        months = read_csv("DimMois.csv")
        self.assertEqual(len(months), 24)
        self.assertEqual([int(row["MoisId"]) for row in months],
                         list(range(1, 25)))
        self.assertEqual(months[0]["AnneeMois"], "2024-01")
        self.assertEqual(months[-1]["AnneeMois"], "2025-12")
        years = {int(row["Annee"]) for row in months}
        self.assertEqual(years, {2024, 2025})

    def test_dimensions_transporteur_zone_type(self):
        carriers = read_csv("DimTransporteur.csv")
        zones = read_csv("DimZone.csv")
        types = read_csv("DimTypeEnvoi.csv")
        self.assertEqual(len(carriers), 6)
        self.assertEqual(len(zones), 7)
        self.assertEqual(len(types), 4)
        for rows, key in ((carriers, "TransporteurId"),
                          (zones, "ZoneId"),
                          (types, "TypeEnvoiId")):
            ids = [int(row[key]) for row in rows]
            self.assertEqual(len(ids), len(set(ids)))


class TestFaits(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = load_facts()
        cls.months = {int(row["MoisId"]): row
                      for row in read_csv("DimMois.csv")}

    def test_volume_et_grain(self):
        self.assertEqual(len(self.facts), 16783)
        ids = [row["LivraisonId"] for row in self.facts]
        self.assertEqual(len(ids), len(set(ids)))

    def test_integrite_referentielle(self):
        carrier_ids = {int(row["TransporteurId"])
                       for row in read_csv("DimTransporteur.csv")}
        zone_ids = {int(row["ZoneId"])
                    for row in read_csv("DimZone.csv")}
        type_ids = {int(row["TypeEnvoiId"])
                    for row in read_csv("DimTypeEnvoi.csv")}
        for row in self.facts:
            self.assertIn(row["MoisId"], self.months)
            self.assertIn(row["TransporteurId"], carrier_ids)
            self.assertIn(row["ZoneId"], zone_ids)
            self.assertIn(row["TypeEnvoiId"], type_ids)

    def test_chaque_mois_a_des_livraisons(self):
        per_month = {month_id: 0 for month_id in self.months}
        for row in self.facts:
            per_month[row["MoisId"]] += 1
        self.assertTrue(all(count > 0 for count in per_month.values()))
        # Pic de fin d'année : décembre 2025 est le plus gros mois,
        # août 2024 le plus petit.
        self.assertEqual(max(per_month, key=per_month.get), 24)
        self.assertEqual(min(per_month, key=per_month.get), 8)

    def test_dates_et_delais_coherents(self):
        for row in self.facts:
            shipped = row["DateExpedition"]
            self.assertEqual(
                (row["DateLivraisonPromise"] - shipped).days,
                row["DelaiPromisJours"])
            self.assertEqual(
                (row["DateLivraisonReelle"] - shipped).days,
                row["DelaiReelJours"])
            self.assertEqual(
                row["RetardJours"],
                row["DelaiReelJours"] - row["DelaiPromisJours"])
            month = self.months[row["MoisId"]]
            self.assertEqual(
                (shipped.year, shipped.month),
                (int(month["Annee"]), int(month["Mois"])))

    def test_indicateurs_coherents(self):
        for row in self.facts:
            self.assertIn(row["ATemps"], (0, 1))
            self.assertIn(row["Incident"], (0, 1))
            self.assertIn(row["Conforme"], (0, 1))
            self.assertEqual(row["ATemps"],
                             1 if row["RetardJours"] <= 0 else 0)
            self.assertEqual(
                row["Conforme"],
                1 if row["ATemps"] and not row["Incident"] else 0)

    def test_bornes_et_montants_positifs(self):
        for row in self.facts:
            self.assertTrue(1 <= row["DelaiPromisJours"] <= 7)
            self.assertTrue(1 <= row["DelaiReelJours"] <= 15)
            self.assertTrue(-2 <= row["RetardJours"] <= 10)
            self.assertGreaterEqual(row["NbColis"], 1)
            self.assertGreater(row["PoidsKg"], 0)
            self.assertGreater(row["CoutTransport"], 0)
            self.assertGreater(row["ValeurMarchandise"], 0)


class TestGenerationDeterministe(unittest.TestCase):
    def test_regeneration_identique(self):
        # Régénérer dans un dossier temporaire doit redonner les
        # mêmes CSV, octet pour octet, que ceux versionnés.
        spec = importlib.util.spec_from_file_location(
            "generer_donnees", BASE_DIR / "scripts" / "generer_donnees.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            module.DATA_DIR = Path(tmp)
            module.main()
            for filename in ("DimMois.csv", "DimTransporteur.csv",
                             "DimZone.csv", "DimTypeEnvoi.csv",
                             "FaitsLivraisons.csv"):
                regenerated = hashlib.sha256(
                    (Path(tmp) / filename).read_bytes()).hexdigest()
                committed = hashlib.sha256(
                    (DATA_DIR / filename).read_bytes()).hexdigest()
                self.assertEqual(regenerated, committed, filename)


if __name__ == "__main__":
    unittest.main()
