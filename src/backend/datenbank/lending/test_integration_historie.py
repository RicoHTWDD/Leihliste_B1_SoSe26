"""
Integrationstests für Issue #41 – Persönliche Ausleihhistorie anzeigen

Teststufe:  Integrationstest über die REST-Schnittstelle (APIClient) mit Testdatenbank,
            wie im Testkonzept docs/technical/test_concept_41.adoc vorgesehen.
            Zusammenspiel Controller → Service → Domäne (historie.py, #210) → Model → MariaDB.
Risiken:    A  fremde Ausleihen sichtbar / Zugriff ohne Anmeldung
            B  falsche Einteilung oder Sortierung (aktuell / vergangen)
            C  Fehler bei fehlendem Zustand
Testdaten:  erfunden, werden direkt über die Models angelegt (Vorbild: inventory/tests.py).

Ausführen:  docker compose exec backend pytest lending -v
"""
from datetime import date, timedelta

from django.test import TestCase
from rest_framework.test import APIClient

from inventory.models import Gegenstandsexemplar, Gegenstandstyp, Zustand
from lending.models import Ausleihe, Ausleihstatus
from organisations.models import Organisation
from users.models import Nutzer

ADRESSE = "/api/lending/ausleihhistorie/"
HEUTE = date.today()


def tag(n):
    return HEUTE + timedelta(days=n)


class MitTestdaten(TestCase):
    """Nina und Max mit je eigenen Ausleihen; jede Testmethode startet mit diesem Stand."""

    @classmethod
    def setUpTestData(cls):
        org = Organisation.objects.create(name="TU Muster", organisationstyp="hochschule")
        cls.nina = Nutzer.objects.create(organisation=org, vollstaendiger_name="Nina",
                                         email="nina@example.de", passwort_hash="x")
        cls.max = Nutzer.objects.create(organisation=org, vollstaendiger_name="Max",
                                        email="max@example.de", passwort_hash="x")
        cls.laptop = cls._exemplar(org, "Laptop", "T-1")
        cls.beamer = cls._exemplar(org, "Beamer", "T-2")
        cls.kamera = cls._exemplar(org, "Kamera", "T-3")

    @staticmethod
    def _exemplar(org, name, nummer):
        typ = Gegenstandstyp.objects.create(organisation=org, name=name, maximale_ausleihzeit=14)
        return Gegenstandsexemplar.objects.create(gegenstand=typ, inventarnummer=nummer)

    def ausleihe(self, nutzer, exemplar, ab, bis, zurueck=None,
                 status=Ausleihstatus.AKTIV, vorher=None, nachher=None):
        return Ausleihe.objects.create(
            nutzer=nutzer, gegenstandsexemplar=exemplar,
            ausleihdatum=tag(ab), faelligkeitsdatum=tag(bis),
            tatsaechliches_rueckgabedatum=tag(zurueck) if zurueck is not None else None,
            ausleihstatus=status, zustand_vorher=vorher, zustand_nachher=nachher,
        )

    def abrufen(self, nutzer=None, adresse=ADRESSE):
        client = APIClient()
        if nutzer is not None:
            client.force_authenticate(user=nutzer)  # Anmeldung simuliert (#16 noch offen)
        return client.get(adresse)


# ---------------------------------------------------------------- Risiko A: nur eigene Ausleihen (AK 1)

class ZugriffTest(MitTestdaten):

    def test_ohne_anmeldung_401(self):
        antwort = self.abrufen()
        self.assertEqual(antwort.status_code, 401)

    def test_nur_eigene_ausleihen(self):
        self.ausleihe(self.nina, self.laptop, -2, 5)
        self.ausleihe(self.max, self.beamer, -2, 5)

        daten = self.abrufen(self.nina).json()

        self.assertEqual([a["bezeichnung"] for a in daten["aktuelle"]], ["Laptop"])

    def test_parameter_nutzer_wird_ignoriert(self):
        self.ausleihe(self.max, self.beamer, -2, 5)

        daten = self.abrufen(self.nina, f"{ADRESSE}?nutzer={self.max.id}").json()

        self.assertEqual(daten["aktuelle"], [])
        self.assertEqual(daten["vergangene"], [])


# ---------------------------------------------------------------- Risiko B: Einteilung und Sortierung (AK 2, 3, 7, 8)

class EinteilungTest(MitTestdaten):

    def test_alle_vier_status_richtig_eingeteilt(self):
        self.ausleihe(self.nina, self.laptop, -3, 4, status=Ausleihstatus.AKTIV)
        self.ausleihe(self.nina, self.beamer, -9, -1, status=Ausleihstatus.UEBERFAELLIG)
        self.ausleihe(self.nina, self.kamera, -20, -10, zurueck=-11, status=Ausleihstatus.ZURUECKGEGEBEN)
        self.ausleihe(self.nina, self.laptop, -6, -4, status=Ausleihstatus.STORNIERT)

        daten = self.abrufen(self.nina).json()

        self.assertEqual([a["status"] for a in daten["aktuelle"]], ["ueberfaellig", "aktiv"])
        self.assertEqual([a["status"] for a in daten["vergangene"]], ["zurueckgegeben", "storniert"])

    def test_aktuelle_nach_enddatum_aufsteigend(self):
        self.ausleihe(self.nina, self.laptop, -1, 10)
        self.ausleihe(self.nina, self.beamer, -1, 2)
        self.ausleihe(self.nina, self.kamera, -1, 6)

        daten = self.abrufen(self.nina).json()

        self.assertEqual([a["bezeichnung"] for a in daten["aktuelle"]], ["Beamer", "Kamera", "Laptop"])

    def test_vergangene_nach_rueckgabe_absteigend_stornierte_am_ende(self):
        self.ausleihe(self.nina, self.laptop, -30, -20, zurueck=-21, status=Ausleihstatus.ZURUECKGEGEBEN)
        self.ausleihe(self.nina, self.kamera, -3, -1, status=Ausleihstatus.STORNIERT)
        self.ausleihe(self.nina, self.beamer, -10, -5, zurueck=-6, status=Ausleihstatus.ZURUECKGEGEBEN)

        daten = self.abrufen(self.nina).json()

        self.assertEqual([a["bezeichnung"] for a in daten["vergangene"]], ["Beamer", "Laptop", "Kamera"])


# ---------------------------------------------------------------- Angaben je Ausleihe (AK 4–6), Risiko C

class AngabenTest(MitTestdaten):

    def test_angaben_einer_vergangenen_ausleihe(self):
        self.ausleihe(self.nina, self.laptop, -10, -3, zurueck=-4, status=Ausleihstatus.ZURUECKGEGEBEN,
                      vorher=Zustand.GUT, nachher=Zustand.BESCHAEDIGT)

        eintrag = self.abrufen(self.nina).json()["vergangene"][0]

        self.assertEqual(eintrag, {
            "bezeichnung": "Laptop",
            "ausleihdatum": tag(-10).isoformat(),
            "enddatum": tag(-3).isoformat(),
            "status": "zurueckgegeben",
            "rueckgabedatum": tag(-4).isoformat(),
            "zustand_vorher": "gut",
            "zustand_nachher": "beschaedigt",
        })

    def test_fehlender_zustand_ergibt_200_und_leere_angaben(self):
        # beide, einer, keiner hinterlegt
        self.ausleihe(self.nina, self.laptop, -10, -3, zurueck=-4, status=Ausleihstatus.ZURUECKGEGEBEN,
                      vorher=Zustand.GUT, nachher=Zustand.GUT)
        self.ausleihe(self.nina, self.beamer, -10, -3, zurueck=-5, status=Ausleihstatus.ZURUECKGEGEBEN,
                      vorher=Zustand.GUT)
        self.ausleihe(self.nina, self.kamera, -10, -3, zurueck=-6, status=Ausleihstatus.ZURUECKGEGEBEN)

        antwort = self.abrufen(self.nina)

        self.assertEqual(antwort.status_code, 200)
        zustaende = [(a["zustand_vorher"], a["zustand_nachher"]) for a in antwort.json()["vergangene"]]
        self.assertEqual(zustaende, [("gut", "gut"), ("gut", None), (None, None)])

    def test_aktuelle_ausleihe_ohne_rueckgabedatum(self):
        self.ausleihe(self.nina, self.laptop, -2, 5)
        eintrag = self.abrufen(self.nina).json()["aktuelle"][0]
        self.assertIsNone(eintrag["rueckgabedatum"])


# ---------------------------------------------------------------- Hinweise bei leeren Bereichen (AK 9, 10)

class HinweisTest(MitTestdaten):

    def test_keine_ausleihen_zwei_hinweise(self):
        daten = self.abrufen(self.nina).json()
        self.assertEqual(daten["hinweis_aktuelle"], "Du hast aktuell keine Ausleihen.")
        self.assertEqual(daten["hinweis_vergangene"], "Du hast bisher keine Gegenstände zurückgegeben.")

    def test_nur_aktuelle_kein_hinweis_bei_aktuellen(self):
        self.ausleihe(self.nina, self.laptop, -2, 5)
        daten = self.abrufen(self.nina).json()
        self.assertIsNone(daten["hinweis_aktuelle"])
        self.assertEqual(daten["hinweis_vergangene"], "Du hast bisher keine Gegenstände zurückgegeben.")