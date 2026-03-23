"""Tests für die LaVita-Relevanz-Scoring-Logik.

Deckt Grenzfälle und Grauzonen ab. Alle Produkte basieren auf echten
Marktbeobachtungen oder direkten Website-Beispielen.

Ausführen:
    python manage.py test marketradar.app.tests.test_relevance -v 2
"""

import unittest

from marketradar.app.relevance import score_product, effective_score


# Schwellenwerte (aus MANUAL_RELEVANCE_SCORES)
SEHR_STRENG_THRESHOLD  = 4
STRENG_THRESHOLD       = 3
NORMAL_THRESHOLD       = 1
LOCKER_THRESHOLD       = 0
IRRELEVANT_THRESHOLD   = -1


def label(score: int) -> str:
    if score >= SEHR_STRENG_THRESHOLD:
        return "Sehr streng"
    if score >= STRENG_THRESHOLD:
        return "Streng"
    if score >= NORMAL_THRESHOLD:
        return "Normal"
    if score >= LOCKER_THRESHOLD:
        return "Locker"
    return "Irrelevant"


class TestDirectCompetitors(unittest.TestCase):
    """Direkte LaVita-Konkurrenten – müssen Streng oder Sehr streng (≥3) sein."""

    cases = [
        # (name, category, description, expected_min_score)
        ("LaVita Vitalstoffkonzentrat 500 ml", "Flüssig / Konzentrat", "", 3),
        ("Orthomol Immun Sport Direktgranulat", "", "", 3),
        ("Juice Plus+ Capsules Fruit & Vegetable", "", "", 3),
        ("FitLine Activize Oxyplus", "", "", 3),
        ("Cellagon Gold", "", "", 3),
        ("Regulatpro Bio Konzentrat", "", "", 3),
        ("Dr. Wolz Vitalkomplex", "", "", 3),
        ("Dr. Wolz Zell Oxygen", "", "", 3),
        ("Lebenskraftpur Basenbad Konzentrat", "", "", 3),
    ]

    def test_all(self):
        for name, cat, desc, min_score in self.cases:
            with self.subTest(name=name):
                s = score_product(name, cat, desc)
                self.assertGreaterEqual(
                    s, min_score,
                    f"'{name}': erwarte ≥{min_score} ({label(min_score)}), bekam {s} ({label(s)})"
                )


class TestStrongSupplements(unittest.TestCase):
    """Starke Supplement-Signale – müssen Normal oder höher (≥1) sein."""

    cases = [
        ("Doppelherz Multi + Immun Liquid", "", "", 1),
        ("Salus Eisen Vital Tonikum", "", "", 1),
        ("Rabenhorst Brennessel Eisen Saft", "", "", 1),
        ("Nature Love Multivitamin + Multimineral Komplex", "", "", 1),
        ("Cellavita Vitamin D Tropfen", "", "", 1),
        ("Taxofit Vitamin C 1000 Depot", "", "", 1),
        ("Naturtreu Bio Vitamin B Komplex", "", "", 1),
        ("GloryFeel Multivitamin Hochdosiert", "", "", 1),
    ]

    def test_all(self):
        for name, cat, desc, min_score in self.cases:
            with self.subTest(name=name):
                s = score_product(name, cat, desc)
                self.assertGreaterEqual(
                    s, min_score,
                    f"'{name}': erwarte ≥{min_score}, bekam {s} ({label(s)})"
                )


class TestNonLiquidForms(unittest.TestCase):
    """Nicht-flüssige Formen (Kapseln, Tabletten, Pulver) – dürfen nicht 'Sehr streng' (≥4) sein."""

    cases = [
        ("Orthomol Immun Direktgranulat", "", "", 4),
        ("Doppelherz Multivitamin Kapseln", "", "", 4),
        ("Nature Love Vitamin D3 K2 Kapseln 180 Stk", "", "", 4),
        ("GloryFeel Omega 3 Kapseln 1000 mg", "", "", 4),
        ("Salus Floradix Eisen Tabletten", "", "", 4),
    ]

    def test_all(self):
        for name, cat, desc, max_score_exclusive in self.cases:
            with self.subTest(name=name):
                s = score_product(name, cat, desc)
                self.assertLess(
                    s, max_score_exclusive,
                    f"'{name}': erwarte <{max_score_exclusive} (nicht 'Sehr streng'), bekam {s} ({label(s)})"
                )


class TestGrayZoneProducts(unittest.TestCase):
    """Grauzonen – Produkte die mit Beschreibung höher bewertet werden sollen.

    Produkte die OHNE Beschreibung neutral erscheinen, aber MIT Beschreibung
    als Supplement/Konkurrent erkannt werden sollen.
    """

    cases = [
        # (name, cat, description, expected_min_score_with_desc)
        (
            "Vitalkomplex Dr. Wolz",
            "",
            "Mit 95 wertvollen Zutaten. 20 ml Tagesdosis. "
            "Sekundäre Pflanzenstoffe. Für Immunsystem und Energie.",
            3,
        ),
        (
            "Basis Aktiv Konzentrat",
            "",
            "Flüssiges Mikronährstoffkonzentrat. Täglich 20 ml in Wasser. "
            "Mit Vitaminen, Mineralstoffen und Spurenelementen.",
            3,
        ),
        (
            "Liquid Multi",
            "Flüssig",
            "Multivitamin-Konzentrat in flüssiger Form. Nahrungsergänzungsmittel "
            "mit 30 Vitaminen und Mineralstoffen. Tagesdosis 25 ml.",
            3,
        ),
    ]

    def test_desc_improves_score(self):
        """Beschreibung soll den Score verbessern."""
        for name, cat, desc, min_with_desc in self.cases:
            with self.subTest(name=name):
                score_without = score_product(name, cat, "")
                score_with = score_product(name, cat, desc)
                self.assertGreaterEqual(
                    score_with, min_with_desc,
                    f"'{name}' MIT Beschreibung: erwarte ≥{min_with_desc}, bekam {score_with}"
                )
                self.assertGreaterEqual(
                    score_with, score_without,
                    f"'{name}': Score mit Beschreibung ({score_with}) "
                    f"sollte ≥ Score ohne Beschreibung ({score_without})"
                )


class TestIrrelevantProducts(unittest.TestCase):
    """Eindeutig irrelevante Produkte – müssen unter 0 (Irrelevant) bleiben."""

    cases = [
        ("WENKO Eckregal Badregal Stahl", "", "", 0),
        ("Hansgrohe Dusch-WC Talis S", "", "", 0),
        ("IKEA KALLAX Regal 77x77 cm", "", "", 0),
        ("Nike Air Max Damen Laufschuhe", "", "", 0),
        ("Capri-Sun Orange 200 ml Karton 10x", "", "", 0),
        ("Granini Orangensaft 1L PET", "", "", 0),
        ("Hohes C Multivitamin", "",  # Fruchtsaft, kein NEM
         "Direktsaft aus Orangen, keine Nahrungsergänzung",
         0),
        ("ERNESTO® Reinigungsmittel Bad & Dusche 1L", "", "", 0),
        ("Dosierpumpe für 500ml Flaschen", "", "", 0),
    ]

    def test_all(self):
        for name, cat, desc, max_score in self.cases:
            with self.subTest(name=name):
                s = score_product(name, cat, desc)
                self.assertLess(
                    s, max_score + 1,
                    f"'{name}': erwarte <{max_score + 1} (Irrelevant), bekam {s} ({label(s)})"
                )


class TestSpecialCases(unittest.TestCase):
    """Spezielle Ausnahmen und Randfälle."""

    def test_empty_product(self):
        self.assertEqual(score_product("", "", ""), 0)

    def test_stück_cap(self):
        """Produkte mit 'Stück' sollen auf max Streng (3) gedeckelt werden."""
        s = score_product("Orthomol Immun 30 Stück", "", "")
        self.assertLessEqual(
            s, 3,
            f"Stück-Produkt: erwarte ≤3, bekam {s}"
        )

    def test_kapseln_cap(self):
        """Nicht-flüssige Formen sollen auf max 3 gedeckelt werden."""
        s = score_product("Mikronährstoffkonzentrat Kapseln", "", "")
        self.assertLessEqual(
            s, 3,
            f"Kapseln-Produkt: erwarte ≤3, bekam {s}"
        )

    def test_bundle_liquid_primary_not_capped(self):
        """Bundle mit Flüssig als Hauptprodukt (ml im Namen) soll NICHT gedeckelt werden.

        Beispiel: „480 ml Konzentrat & 30 Kapseln" → Hauptprodukt ist flüssig,
        die Kapseln sind nur ein Beigabe. Daher kein Non-Liquid-Cap.
        """
        s = score_product(
            "Vital Ultra – 480 ml Mikronährstoffkonzentrat & 30 vegane Eisen Kapseln – Vitamine",
            "Flüssig / Konzentrat",
            "",
        )
        self.assertGreaterEqual(
            s, 4,
            f"Bundle (480 ml + Kapseln): erwarte ≥4, bekam {s}"
        )

    def test_buch_very_low(self):
        """Ratgeber/Bücher sollen Score ≤ -1 haben."""
        s = score_product("Vitamin Ratgeber Buch", "", "")
        self.assertLessEqual(
            s, -1,
            f"Buch: erwarte ≤-1, bekam {s}"
        )

    def test_dr_wolz_tier3(self):
        """Dr. Wolz ist direkter Konkurrent (Tier3 = +3)."""
        s = score_product("Dr. Wolz Produkt", "", "")
        self.assertGreaterEqual(
            s, 3,
            f"Dr. Wolz ohne Zusatz: erwarte ≥3, bekam {s}"
        )

    def test_komplex_is_tier2(self):
        """'Komplex' alleine gibt Tier2 Score (+2)."""
        s = score_product("Vitamin Komplex", "", "")
        self.assertGreaterEqual(
            s, 2,
            f"'Komplex': erwarte ≥2, bekam {s}"
        )

    def test_description_improves_score(self):
        """Eine relevante Beschreibung soll den Score verbessern oder gleich lassen."""
        base = score_product("Produkt ABC", "", "")
        with_desc = score_product(
            "Produkt ABC", "",
            "20 ml Tagesdosis. Mikronährstoff Konzentrat. Immunsystem."
        )
        self.assertGreaterEqual(with_desc, base, "Beschreibung soll Score nicht verschlechtern")

    def test_pet_products_are_capped(self):
        """Tier-/Haustierprodukte sollen nicht als LaVita-Konkurrenten durchrutschen."""
        s = score_product(
            "15-in-1 Multivitamintropfen für Katzen",
            "Flüssig / Konzentrat",
            "Nahrungsergänzung mit Vitaminen für Haustiere, Tierart: Katze",
        )
        self.assertLessEqual(s, -1, f"Pet-Produkt: erwarte ≤-1, bekam {s}")

    def test_human_product_not_capped_as_pet(self):
        """Menschliche Supplements sollen weiterhin normal bewertet werden."""
        s = score_product(
            "Multivitamin Konzentrat für Erwachsene",
            "Flüssig / Konzentrat",
            "Nahrungsergänzung mit Vitaminen und Mineralstoffen für das Immunsystem",
        )
        self.assertGreaterEqual(s, 3, f"Human-Produkt: erwarte ≥3, bekam {s}")

    def test_liquid_product_not_capped_by_description_mentions(self):
        """Kapseln/Tabletten im Beschreibungstext dürfen Flüssig-Produkte nicht deckeln."""
        s = score_product(
            "Vital Ultra 480 ml Mikronährstoffkonzentrat",
            "Flüssig / Konzentrat",
            "Flüssiges Konzentrat, leichter einzunehmen als Kapseln oder Tabletten.",
        )
        self.assertGreaterEqual(s, 4, f"Flüssig-Produkt: erwarte ≥4, bekam {s}")

    def test_powder_products_are_always_capped(self):
        """Produkte mit Pulver/Getränkepulver sollen nie Sehr streng erreichen."""
        s = score_product(
            "InnoNature Stoffwechseldrink Vitamin C Getränkepulver",
            "Flüssig / Konzentrat",
            "Veganes Supplement mit Vitamin C",
        )
        self.assertLessEqual(s, 3, f"Pulver-Produkt: erwarte ≤3, bekam {s}")

    def test_topical_cosmetic_is_capped(self):
        """Topische Kosmetik soll trotz Vitamin-Signalen nicht als Konkurrent zählen."""
        s = score_product(
            "Gesichtscreme Vitamin C Glow GARNIER BIO",
            "Hautpflege",
            "Feuchtigkeitscreme für strahlende Haut",
        )
        self.assertLessEqual(s, -1, f"Kosmetik-Produkt: erwarte ≤-1, bekam {s}")

    def test_oral_beauty_supplement_not_capped_as_cosmetic(self):
        """Orale Beauty-Supplements dürfen nicht durch Kosmetik-Cap blockiert werden."""
        s = score_product(
            "Beauty Glow Vitamin C Drink",
            "Flüssig / Nahrungsergänzung",
            "Tagesdosis 20 ml zum Trinken",
        )
        self.assertGreaterEqual(s, 1, f"Orales Supplement: erwarte ≥1, bekam {s}")


if __name__ == "__main__":
    import django
    import os
    import sys
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__)))))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "marketradar.settings")
    django.setup()
    unittest.main(verbosity=2)
