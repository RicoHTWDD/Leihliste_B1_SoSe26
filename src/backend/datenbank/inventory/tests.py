"""
Tests für Issue #33 – Gegenstand erfassen, bearbeiten und löschen

Aufbau:
  1. Domäne         – jede fachliche Regel einmal (erlaubt + verboten), ohne Datenbank
  2. Schnittstelle  – jeder Endpunkt mit seinen wichtigen Statuscodes
  3. Service        – nur was über die Schnittstelle nicht sichtbar ist
  4. Admin          – zweiter Schreibweg hält dieselben Regeln ein

Ausführen:   docker compose exec backend python manage.py test inventory
"""
import datetime
import io
import shutil
import tempfile
from unittest import mock   # ersetzt im Test kurz eine Funktion

from PIL import Image
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings

from django.contrib.auth.models import Permission, User
from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient

from inventory.domaene import regeln
from inventory.domaene.regeln import RegelVerstoss
from inventory.infrastruktur.models import (
    Gegenstandsexemplar, Gegenstandstyp, Kategorie, Standort)
from inventory.service import typen, exemplare, kategorien, standorte
from inventory.infrastruktur import (location_repository, category_repository,)
from lending.models import Ausleihanfrage
from organisations.models import Organisation
from users.models import Nutzer


# =============================================================================
# 1. Domäne – ohne Datenbank (SimpleTestCase)
# =============================================================================

def exemplar(**abweichungen):
    """Gültige Exemplar-Daten; einzelne Werte lassen sich überschreiben."""
    daten = {"gegenstand": 1, "standort": 1, "inventarnummer": "INV-1",
             "zustand": "gut", "verfuegbarkeitsstatus": "verfuegbar"}
    daten.update(abweichungen)
    return daten


def typ(**abweichungen):
    """Gültige Typ-Daten mit einem Exemplar."""
    daten = {"name": "Laptop", "beschreibung": "Leihlaptop", "kategorie": 1,
             "maximale_ausleihzeit": 14,
             "exemplare": [{"standort": 1, "inventarnummer": "INV-1", "zustand": "gut",
                            "verfuegbarkeitsstatus": "verfuegbar"}]}
    daten.update(abweichungen)
    return daten


class RegelnTest(SimpleTestCase):

    # Pflichtfelder
    def test_pflichtfelder_alle_fehler_auf_einmal(self):
        with self.assertRaises(RegelVerstoss) as fall:
            regeln.pruefe_exemplar_anlegen({})
        self.assertEqual(set(fall.exception.feldfehler),
                         {"gegenstand", "standort", "inventarnummer", "zustand", "verfuegbarkeitsstatus"})

    # defekt/verloren ⇒ nicht verfügbar
    def test_defekt_und_verfuegbar_verboten(self):
        with self.assertRaises(RegelVerstoss) as fall:
            regeln.pruefe_exemplar_anlegen(exemplar(zustand="defekt"))
        self.assertIn("verfuegbarkeitsstatus", fall.exception.feldfehler)

    def test_defekt_und_nicht_verfuegbar_erlaubt(self):
        regeln.pruefe_exemplar_anlegen(exemplar(zustand="defekt",
                                                verfuegbarkeitsstatus="nicht_verfuegbar"))

    def test_bearbeiten_prueft_stand_nach_der_aenderung(self):
        with self.assertRaises(RegelVerstoss):
            regeln.pruefe_exemplar_bearbeiten(exemplar(), {"zustand": "verloren"})
        regeln.pruefe_exemplar_bearbeiten(
            exemplar(), {"zustand": "verloren", "verfuegbarkeitsstatus": "nicht_verfuegbar"})

    # Name ≤ 100 Zeichen
    def test_name_100_erlaubt_101_verboten(self):
        regeln.pruefe_typ_anlegen(typ(name="x" * 100))
        with self.assertRaises(RegelVerstoss) as fall:
            regeln.pruefe_typ_anlegen(typ(name="x" * 101))
        self.assertIn("name", fall.exception.feldfehler)

    # Typ braucht mindestens ein Exemplar
    def test_typ_ohne_exemplar_verboten(self):
        with self.assertRaises(RegelVerstoss) as fall:
            regeln.pruefe_typ_anlegen(typ(exemplare=[]))
        self.assertIn("exemplare", fall.exception.feldfehler)

    # Letztes Exemplar nicht einzeln löschen
    def test_letztes_exemplar_nicht_loeschen(self):
        regeln.pruefe_exemplar_loeschung(2)
        with self.assertRaises(RegelVerstoss) as fall:
            regeln.pruefe_exemplar_loeschung(1)
        self.assertEqual(fall.exception.code, regeln.LETZTES_EXEMPLAR)

    # Bild: JPG/PNG, höchstens 200 kB
    def test_bild_regeln(self):
        self.assertEqual(regeln.pruefe_bild(None), {})                       # kein Bild erlaubt
        self.assertEqual(regeln.pruefe_bild(("foto.JPG", 200 * 1024)), {})   # genau 200 kB erlaubt
        self.assertIn("bild", regeln.pruefe_bild(("foto.png", 200 * 1024 + 1)))
        self.assertIn("bild", regeln.pruefe_bild(("foto.gif", 1000)))

    # Typ mit Ausleihanfragen nicht löschen
    def test_typ_mit_anfragen_nicht_loeschen(self):
        regeln.pruefe_typ_loeschung(0)
        with self.assertRaises(RegelVerstoss) as fall:
            regeln.pruefe_typ_loeschung(3)
        self.assertEqual(fall.exception.code, regeln.ANFRAGEN_VORHANDEN)

class ReferenzdatenRegelnTest(SimpleTestCase):

    def test_beschreibung_mit_hoechstens_500_zeichen(self):
        for pruefen in (regeln.pruefe_referenzdaten_anlegen,
                        regeln.pruefe_referenzdaten_bearbeiten):
            with self.subTest(pruefung=pruefen.__name__):
                pruefen({"name": "Technik", "beschreibung": "x" * 500})
                with self.assertRaises(RegelVerstoss) as fall:
                    pruefen({"name": "Technik", "beschreibung": "x" * 501})
                self.assertEqual(fall.exception.feldfehler, {
                    "beschreibung": ["Die Beschreibung darf höchstens 500 Zeichen haben."],
                })

    def test_anlegen_meldet_leere_pflichtfelder(self):
        with self.assertRaises(RegelVerstoss) as fall:
            regeln.pruefe_referenzdaten_anlegen({
                "name": " ",
                "beschreibung": "",
            })

        self.assertEqual(
            set(fall.exception.feldfehler),
            {"name", "beschreibung"},
        )

    def test_name_mit_100_zeichen_ist_erlaubt(self):
        regeln.pruefe_referenzdaten_anlegen({
            "name": "x" * 100,
            "beschreibung": "Beschreibung",
        })

    def test_name_mit_101_zeichen_wird_abgelehnt(self):
        with self.assertRaises(RegelVerstoss) as fall:
            regeln.pruefe_referenzdaten_anlegen({
                "name": "x" * 101,
                "beschreibung": "Beschreibung",
            })

        self.assertIn("name", fall.exception.feldfehler)

    def test_bearbeiten_erlaubt_partielle_gueltige_aenderung(self):
        regeln.pruefe_referenzdaten_bearbeiten({
            "beschreibung": "Neue Beschreibung",
        })

    def test_bearbeiten_lehnt_leeres_geaendertes_feld_ab(self):
        with self.assertRaises(RegelVerstoss) as fall:
            regeln.pruefe_referenzdaten_bearbeiten({
                "beschreibung": " ",
            })

        self.assertIn("beschreibung", fall.exception.feldfehler)

# =============================================================================
# Gemeinsame Testdaten für alle Tests mit Datenbank
# =============================================================================

class MitTestdaten(TestCase):
    """Vor jedem Test: 1 Organisation, 1 Kategorie, 1 Standort,
    Typ "Laptop" mit 2 verfügbaren Exemplaren (INV-1, INV-2)."""

    def setUp(self):
        self.client = APIClient()
        self.org = Organisation.objects.create(
            name="HTW",
            organisationstyp="hochschule",
            seed_key="test:organisation:htw",
            is_seed=True,
        )
        self.org2 = Organisation.objects.create(
            name="Andere HTW",
            organisationstyp="hochschule",
        )

        self.kategorie = Kategorie.objects.create(
            organisation=self.org,
            name="Technik",
            beschreibung="Technische Geräte",
        )
        self.standort = Standort.objects.create(
            organisation=self.org,
            name="Raum Z 101",
            beschreibung="Raum im Hauptgebäude",
        )
        self.lager = Standort.objects.create(
            organisation=self.org,
            name="Lager",
            beschreibung="Lagerraum",
        )

        self.typ = Gegenstandstyp.objects.create(
            organisation=self.org, kategorie=self.kategorie,
            name="Laptop", beschreibung="Leihlaptop", maximale_ausleihzeit=14)
        self.e1 = Gegenstandsexemplar.objects.create(
            gegenstand=self.typ, standort=self.standort, inventarnummer="INV-1", zustand="gut",
            verfuegbarkeitsstatus="verfuegbar")
        self.e2 = Gegenstandsexemplar.objects.create(
            gegenstand=self.typ, standort=self.standort, inventarnummer="INV-2", zustand="gut",
            verfuegbarkeitsstatus="verfuegbar")

    def anfrage_anlegen(self):
        """Eine Ausleihanfrage zum Typ – danach ist der Typ nicht mehr löschbar."""
        nutzer = Nutzer.objects.create(organisation=self.org, vollstaendiger_name="Test",
                                       email="t@t.de", passwort_hash="x")
        heute = datetime.date.today()
        Ausleihanfrage.objects.create(nutzer=nutzer, gegenstand=self.typ, organisation=self.org,
                                      startdatum=heute, enddatum=heute)

    def typ_daten(self, **abweichungen):
        daten = {"name": "Beamer", "beschreibung": "HD-Beamer", "kategorie": self.kategorie.id,
                 "maximale_ausleihzeit": 7,
                 "exemplare": [{"standort": self.standort.id, "inventarnummer": "B-1",
                                "zustand": "gut", "verfuegbarkeitsstatus": "verfuegbar"}]}
        daten.update(abweichungen)
        return daten


# =============================================================================
# 2. Schnittstelle – HTTP-Anfragen wie vom Frontend
# =============================================================================

class AnzeigenApiTest(MitTestdaten):

    def test_uebersicht_und_verfuegbare(self):
        self.client.patch(f"/api/inventory/exemplare/{self.e1.id}/",
                          {"verfuegbarkeitsstatus": "nicht_verfuegbar"}, format="json")
        alle = self.client.get("/api/inventory/alle-exemplare/").json()["results"]
        verfuegbar = self.client.get("/api/inventory/verfuegbare-exemplare/").json()["results"]
        self.assertEqual(len(alle), 2)
        self.assertEqual([e["inventarnummer"] for e in verfuegbar], ["INV-2"])

    def test_detail_200_und_404(self):
        self.assertEqual(self.client.get(f"/api/inventory/exemplare/{self.e1.id}/").status_code, 200)
        self.assertEqual(self.client.get("/api/inventory/exemplare/9999/").status_code, 404)


class ExemplarApiTest(MitTestdaten):
    URL = "/api/inventory/exemplare/"

    def test_anlegen_201(self):
        r = self.client.post(self.URL, exemplar(gegenstand=self.typ.id, standort=self.standort.id, inventarnummer="INV-3"),
                             format="json")
        self.assertEqual(r.status_code, 201)

    def test_anlegen_formatfehler_400(self):
        r = self.client.post(self.URL, exemplar(gegenstand=self.typ.id, standort=self.standort.id, zustand="kaputt"),
                             format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("zustand", r.json())

    def test_anlegen_regelverstoss_400_mit_feldname(self):
        r = self.client.post(self.URL, exemplar(gegenstand=self.typ.id, standort=self.standort.id, inventarnummer="INV-3",
                                                zustand="defekt"), format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("verfuegbarkeitsstatus", r.json())

    def test_anlegen_doppelte_inventarnummer_400(self):
        r = self.client.post(self.URL, exemplar(gegenstand=self.typ.id, standort=self.standort.id, inventarnummer="INV-1"),
                             format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("inventarnummer", r.json())

    def test_bearbeiten_200_400_404(self):
        url = f"{self.URL}{self.e1.id}/"
        self.assertEqual(self.client.patch(url, {"zustand": "verloren"}, format="json").status_code, 400)
        r = self.client.patch(url, {"zustand": "verloren", "verfuegbarkeitsstatus": "nicht_verfuegbar"},
                              format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.client.patch(f"{self.URL}9999/", {}, format="json").status_code, 404)

    def test_loeschen_204_dann_409_letztes(self):
        self.assertEqual(self.client.delete(f"{self.URL}{self.e1.id}/").status_code, 204)
        r = self.client.delete(f"{self.URL}{self.e2.id}/")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["code"], "LETZTES_EXEMPLAR")
        self.assertEqual(self.client.delete(f"{self.URL}9999/").status_code, 404)


@override_settings(
    DEBUG=True,
    INVENTAR_DEMO_ORGANISATION_SEED_KEY="test:organisation:htw",
)
class TypApiTest(MitTestdaten):
    URL = "/api/inventory/typen/"

    def test_lesen_liste_und_detail(self):
        self.assertEqual(self.client.get(self.URL).status_code, 200)
        r = self.client.get(f"{self.URL}{self.typ.id}/")
        self.assertEqual(r.json()["exemplare"], [self.e1.id, self.e2.id])
        self.assertCountEqual(
            [(eintrag["id"], eintrag["inventarnummer"]) for eintrag in r.json()["exemplare_details"]],
            [(self.e1.id, "INV-1"), (self.e2.id, "INV-2")]
        )

    def test_anlegen_201(self):
        r = self.client.post(self.URL, self.typ_daten(), format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(len(r.json()["exemplare"]), 1)
        angelegter_typ = Gegenstandstyp.objects.get(pk=r.json()["id"])
        self.assertEqual(angelegter_typ.organisation_id, self.org.id)

    def test_anlegen_ohne_exemplar_400(self):
        r = self.client.post(self.URL, self.typ_daten(exemplare=[]), format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("exemplare", r.json())

    def test_anlegen_unbekannte_kategorie_400(self):
        r = self.client.post(self.URL, self.typ_daten(kategorie=9999), format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("kategorie", r.json())

    def test_bearbeiten_200_400_404(self):
        url = f"{self.URL}{self.typ.id}/"
        self.assertEqual(self.client.patch(url, {"name": "x" * 101}, format="json").status_code, 400)
        r = self.client.patch(url, {"name": "Laptop Pro"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["name"], "Laptop Pro")
        self.assertEqual(self.client.patch(f"{self.URL}9999/", {"name": "x"},
                                           format="json").status_code, 404)

    def test_loeschen_409_mit_anfrage_dann_204(self):
        self.anfrage_anlegen()
        r = self.client.delete(f"{self.URL}{self.typ.id}/")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["code"], "ANFRAGEN_VORHANDEN")

        Ausleihanfrage.objects.all().delete()
        self.assertEqual(self.client.delete(f"{self.URL}{self.typ.id}/").status_code, 204)
        self.assertEqual(Gegenstandsexemplar.objects.count(), 0)    # Exemplare mitgelöscht
        self.assertEqual(self.client.delete(f"{self.URL}9999/").status_code, 404)


@override_settings(
    DEBUG=True,
    INVENTAR_DEMO_ORGANISATION_SEED_KEY="test:organisation:htw",
)
class StandortAmExemplarApiTest(MitTestdaten):
    """Standort gehört zum Exemplar (PO in #47) und wird aus der Liste gewählt."""
    URL = "/api/inventory/exemplare/"


    def test_standort_liste_liefert_id_und_name(self):
        lager = self.lager

        response = self.client.get("/api/inventory/standorte/")

        self.assertEqual(response.status_code, 200)

        standorte = response.json()["results"]

        self.assertEqual(
            [(eintrag["id"], eintrag["name"]) for eintrag in standorte],
            [(lager.id, "Lager"), (self.standort.id, "Raum Z 101")]
    )

    def test_ausgabe_zeigt_standort_des_exemplars(self):
        r = self.client.get(f"{self.URL}{self.e1.id}/")
        self.assertEqual(r.json()["standort"], "Raum Z 101")
        self.assertEqual(r.json()["standort_id"], self.standort.id)

    def test_anlegen_ohne_standort_400(self):
        daten = exemplar(gegenstand=self.typ.id, inventarnummer="INV-3")
        del daten["standort"]
        r = self.client.post(self.URL, daten, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("standort", r.json())

    def test_anlegen_unbekannter_standort_400(self):
        r = self.client.post(self.URL, exemplar(gegenstand=self.typ.id, standort=9999,
                                                inventarnummer="INV-3"), format="json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["standort"], ["Dieser Standort ist nicht verfügbar oder gehört nicht zu dieser Organisation."])

    def test_standort_eines_exemplars_aendern(self):
        lager = self.lager
        r = self.client.patch(f"{self.URL}{self.e1.id}/", {"standort": lager.id}, format="json")
        self.assertEqual(r.json()["standort"], "Lager")
        self.assertEqual(r.json()["standort_id"], lager.id)
        self.e2.refresh_from_db()
        self.assertEqual(self.e2.standort, self.standort)           # anderes Exemplar unverändert

    def test_archivierter_standort_darf_nur_beibehalten_werden(self):
        self.standort.is_archiviert = True
        self.standort.save(update_fields=["is_archiviert"])
        self.e2.standort = self.lager
        self.e2.save(update_fields=["standort"])
        daten = {"standort": self.standort.id, "inventarnummer": "INV-NEU"}

        self.assertEqual(self.client.patch(f"{self.URL}{self.e1.id}/", daten, format="json").status_code, 200)
        antwort = self.client.patch(
            f"{self.URL}{self.e2.id}/", {"standort": self.standort.id}, format="json",
        )
        self.assertEqual(antwort.status_code, 400)
        self.assertIn("standort", antwort.json())
        self.e1.refresh_from_db()
        self.e2.refresh_from_db()
        self.assertEqual(self.e1.standort_id, self.standort.id)
        self.assertEqual(self.e1.inventarnummer, "INV-NEU")
        self.assertEqual(self.e2.standort_id, self.lager.id)

    def test_typ_anlegen_exemplar_mit_unbekanntem_standort_400(self):
        daten = self.typ_daten()
        daten["exemplare"][0]["standort"] = 9999
        r = self.client.post("/api/inventory/typen/", daten, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("standort", r.json()["exemplare"]["0"])


@override_settings(
    DEBUG=True,
    INVENTAR_DEMO_ORGANISATION_SEED_KEY="test:organisation:htw",
)
class DemoOrganisationskontextApiTest(MitTestdaten):
    URL = "/api/inventory/kategorien/"

    def test_kategorienliste_verwendet_seed_organisation(self):
        Kategorie.objects.create(
            organisation=self.org2,
            name="Fremde Kategorie",
            beschreibung="Gehört einer anderen Organisation",
        )

        response = self.client.get(self.URL)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [eintrag["id"] for eintrag in response.json()["results"]],
            [self.kategorie.id],
        )

    @override_settings(INVENTAR_DEMO_ORGANISATION_SEED_KEY="")
    def test_ohne_demo_bleibt_referenzdatenverwaltung_gesperrt(self):
        antworten = (
            self.client.get(self.URL),
            self.client.get(f"/api/inventory/standorte/{self.standort.pk}/"),
            self.client.post("/api/inventory/standorte/", {
                "name": "Neu", "beschreibung": "Test",
            }, format="json"),
        )

        for antwort in antworten:
            with self.subTest(pfad=antwort.wsgi_request.path):
                self.assertEqual(antwort.status_code, 403)
                self.assertEqual(antwort.data["detail"].code, "not_authenticated")

    def test_standortliste_und_typ_anlegen_mit_und_ohne_demo(self):
        ort = Standort.objects.create(
            organisation=self.org2, name="Anderer Standort", beschreibung="Test",
        )
        kategorie = Kategorie.objects.create(
            organisation=self.org2, name="Andere Kategorie", beschreibung="Test",
        )
        url = "/api/inventory/standorte/"
        liste = self.client.get(url)
        self.assertEqual(liste.status_code, 200)
        self.assertEqual({e["id"] for e in liste.json()["results"]}, {self.lager.id, self.standort.id})
        daten = self.typ_daten(kategorie=kategorie.id)
        daten["exemplare"][0]["standort"] = ort.id
        antwort = self.client.post("/api/inventory/typen/", daten, format="json")
        self.assertEqual(antwort.status_code, 400)
        self.assertIn("kategorie", antwort.json())

        with override_settings(INVENTAR_DEMO_ORGANISATION_SEED_KEY=""):
            liste = self.client.get(url)
            self.assertEqual(liste.status_code, 200)
            self.assertEqual(liste.json()["results"], [
                {"id": ort.id, "name": ort.name},
                {"id": self.lager.id, "name": self.lager.name},
                {"id": self.standort.id, "name": self.standort.name},
            ])
            antwort = self.client.post("/api/inventory/typen/", daten, format="json")
            self.assertEqual(antwort.status_code, 201)
            typ = Gegenstandstyp.objects.get(pk=antwort.json()["id"])
            self.assertEqual(typ.organisation_id, self.org2.id)

    def test_fremde_zuordnungen_mit_und_ohne_demo(self):
        ort = Standort.objects.create(
            organisation=self.org2, name="Fremder Standort", beschreibung="Test",
        )
        kategorie = Kategorie.objects.create(
            organisation=self.org2, name="Fremde Kategorie", beschreibung="Test",
        )
        for key in ("test:organisation:htw", ""):
            with self.subTest(key=key), override_settings(INVENTAR_DEMO_ORGANISATION_SEED_KEY=key):
                antwort = self.client.post(
                    "/api/inventory/typen/", self.typ_daten(kategorie=kategorie.id), format="json",
                )
                self.assertEqual(antwort.status_code, 400)
                self.assertIn("kategorie", antwort.json())

                daten = self.typ_daten()
                daten["exemplare"].append(dict(
                    daten["exemplare"][0], standort=ort.id, inventarnummer="B-2",
                ))
                antwort = self.client.post("/api/inventory/typen/", daten, format="json")
                self.assertEqual(antwort.status_code, 400)
                self.assertIn("standort", antwort.json()["exemplare"]["1"])
                self.assertFalse(Gegenstandstyp.objects.filter(name="Beamer").exists())

    @override_settings(INVENTAR_DEMO_ORGANISATION_SEED_KEY="")
    def test_ohne_demo_ungueltiger_oder_fehlender_erster_standort(self):
        daten = self.typ_daten()
        daten["exemplare"][0]["standort"] = 9999
        antwort = self.client.post("/api/inventory/typen/", daten, format="json")
        self.assertEqual(antwort.status_code, 400)
        self.assertIn("standort", antwort.json()["exemplare"]["0"])

        del daten["exemplare"][0]["standort"]
        antwort = self.client.post("/api/inventory/typen/", daten, format="json")
        self.assertEqual(antwort.status_code, 400)
        self.assertIn("standort", antwort.json()["exemplare"]["0"])

    @override_settings(INVENTAR_DEMO_ORGANISATION_SEED_KEY="test:organisation:unbekannt")
    def test_fehlende_seed_organisation_weist_anfrage_ab(self):
        self.assertEqual(self.client.get(self.URL).status_code, 403)

    def test_organisation_ohne_seed_markierung_weist_anfrage_ab(self):
        self.org.is_seed = False
        self.org.save(update_fields=["is_seed"])

        self.assertEqual(self.client.get(self.URL).status_code, 403)

    @override_settings(DEBUG=False)
    def test_deaktiviertes_debug_weist_anfrage_ab(self):
        self.assertEqual(self.client.get(self.URL).status_code, 403)


def bilddatei(name="foto.png", format="PNG", gross=False):
    """Erzeugt ein echtes Bild im Speicher – wie ein Upload aus dem Browser.
    gross=True: 400×400 Pixel Rauschen, als PNG ca. 330 kB (also über 200 kB)."""
    puffer = io.BytesIO()
    if gross:
        bild = Image.effect_noise((400, 400), 100).convert("RGB")
    else:
        bild = Image.new("RGB", (10, 10), "red")
    bild.save(puffer, format=format)
    return SimpleUploadedFile(name, puffer.getvalue(), content_type=f"image/{format.lower()}")

class ReferenzdatenApiTest(MitTestdaten):
    """API-Tests für Kategorien und Standorte mit festgelegtem Organisationskontext."""

    def _organisation_patch(self, viewset_name):
        return mock.patch(
            f"inventory.controller.views.{viewset_name}.get_organisation_id",
            return_value=self.org.id,
        )

    def test_kategorie_anlegen_201(self):
        with self._organisation_patch("KategorieViewSet"):
            response = self.client.post(
                "/api/inventory/kategorien/",
                {
                    "name": "Foto",
                    "beschreibung": "Kameras und Zubehör",
                },
                format="json",
            )

        self.assertEqual(response.status_code, 201)
        kategorie = Kategorie.objects.get(name="Foto")
        self.assertEqual(kategorie.organisation_id, self.org.id)

    def test_kategorien_liste_und_detail_beachten_organisation(self):
        fremde_kategorie = Kategorie.objects.create(
            organisation=self.org2,
            name="Fremde Kategorie",
            beschreibung="Gehört einer anderen Organisation",
        )

        with self._organisation_patch("KategorieViewSet"):
            response = self.client.get("/api/inventory/kategorien/")
            fremde_detail = self.client.get(
                f"/api/inventory/kategorien/{fremde_kategorie.id}/"
            )

        self.assertEqual(response.status_code, 200)
        ids = {eintrag["id"] for eintrag in response.data["results"]}
        self.assertIn(self.kategorie.id, ids)
        self.assertNotIn(fremde_kategorie.id, ids)
        self.assertEqual(fremde_detail.status_code, 404)

    def test_kategorie_bearbeiten_erhaelt_typzuordnung(self):
        with self._organisation_patch("KategorieViewSet"):
            response = self.client.patch(
                f"/api/inventory/kategorien/{self.kategorie.id}/",
                {"beschreibung": "Aktualisierte Beschreibung"},
                format="json",
            )

        self.assertEqual(response.status_code, 200)
        self.kategorie.refresh_from_db()
        self.typ.refresh_from_db()

        self.assertEqual(self.kategorie.beschreibung, "Aktualisierte Beschreibung")
        self.assertEqual(self.typ.kategorie_id, self.kategorie.id)

    def test_kategorie_name_ueber_100_zeichen_wird_abgelehnt(self):
        with self._organisation_patch("KategorieViewSet"):
            response = self.client.post(
                "/api/inventory/kategorien/",
                {
                    "name": "x" * 101,
                    "beschreibung": "Zu langer Name",
                },
                format="json",
            )

        self.assertEqual(response.status_code, 400)
        self.assertIn("name", response.data)
        self.assertFalse(Kategorie.objects.filter(name="x" * 101).exists())

    def test_standort_anlegen_201(self):
        with self._organisation_patch("StandortViewSet"):
            response = self.client.post(
                "/api/inventory/standorte/",
                {
                    "name": "Raum A 101",
                    "beschreibung": "Hauptgebäude",
                },
                format="json",
            )

        self.assertEqual(response.status_code, 201)
        standort = Standort.objects.get(name="Raum A 101")
        self.assertEqual(standort.organisation_id, self.org.id)

    @override_settings(
        DEBUG=True,
        INVENTAR_DEMO_ORGANISATION_SEED_KEY="test:organisation:htw",
    )
    def test_standorte_liste_und_detail_beachten_organisation(self):
        fremder_standort = Standort.objects.create(
            organisation=self.org2,
            name="Fremder Standort",
            beschreibung="Gehört einer anderen Organisation",
        )

        with self._organisation_patch("StandortViewSet"):
            response = self.client.get("/api/inventory/standorte/")
            fremdes_detail = self.client.get(
                f"/api/inventory/standorte/{fremder_standort.id}/"
            )

        self.assertEqual(response.status_code, 200)
        ids = {eintrag["id"] for eintrag in response.data["results"]}
        self.assertIn(self.standort.id, ids)
        self.assertNotIn(fremder_standort.id, ids)
        self.assertEqual(fremdes_detail.status_code, 404)

    def test_standort_bearbeiten_erhaelt_exemplarzuordnungen(self):
        with self._organisation_patch("StandortViewSet"):
            response = self.client.patch(
                f"/api/inventory/standorte/{self.standort.id}/",
                {"beschreibung": "Aktualisierte Beschreibung"},
                format="json",
            )

        self.assertEqual(response.status_code, 200)
        self.standort.refresh_from_db()
        self.e1.refresh_from_db()
        self.e2.refresh_from_db()

        self.assertEqual(self.standort.beschreibung, "Aktualisierte Beschreibung")
        self.assertEqual(self.e1.standort_id, self.standort.id)
        self.assertEqual(self.e2.standort_id, self.standort.id)

    def test_leere_standort_beschreibung_wird_abgelehnt(self):
        with self._organisation_patch("StandortViewSet"):
            response = self.client.post(
                "/api/inventory/standorte/",
                {
                    "name": "Raum B 202",
                    "beschreibung": "",
                },
                format="json",
            )

        self.assertEqual(response.status_code, 400)
        self.assertIn("beschreibung", response.data)
        self.assertFalse(Standort.objects.filter(name="Raum B 202").exists())


@override_settings(
    DEBUG=True,
    INVENTAR_DEMO_ORGANISATION_SEED_KEY="test:organisation:htw",
)
class ReferenzdatenValidierungApiTest(MitTestdaten):
    def setUp(self):
        super().setUp()
        self.referenzdaten = (
            ("/api/inventory/kategorien/", self.kategorie),
            ("/api/inventory/standorte/", self.standort),
        )

    def test_duplikate_beim_anlegen_und_bearbeiten_sind_namensfehler(self):
        erwartet = {"name": ["Dieser Name wird in der Organisation bereits verwendet."]}
        for url, objekt in self.referenzdaten:
            with self.subTest(url=url):
                model = type(objekt)
                anderes_objekt = model.objects.create(
                    organisation=self.org, name="Belegt", beschreibung="Unverändert",
                )

                angelegt = self.client.post(url, {
                    "name": f" {objekt.name} ", "beschreibung": "Duplikat",
                }, format="json")
                bearbeitet = self.client.patch(f"{url}{anderes_objekt.pk}/", {
                    "name": objekt.name, "beschreibung": "Geändert",
                }, format="json")

                for antwort in (angelegt, bearbeitet):
                    with self.subTest(methode=antwort.wsgi_request.method):
                        self.assertEqual(antwort.status_code, 400)
                        self.assertEqual(antwort.json(), erwartet)
                self.assertEqual(model.objects.filter(organisation=self.org, name=objekt.name).count(), 1)
                anderes_objekt.refresh_from_db()
                self.assertEqual(anderes_objekt.name, "Belegt")
                self.assertEqual(anderes_objekt.beschreibung, "Unverändert")

    def test_name_einer_anderen_organisation_ist_bei_partiellem_patch_erlaubt(self):
        for url, objekt in self.referenzdaten:
            with self.subTest(url=url):
                type(objekt).objects.create(
                    organisation=self.org2, name="Gemeinsamer Name", beschreibung="Fremd",
                )
                bisherige_beschreibung = objekt.beschreibung

                antwort = self.client.patch(f"{url}{objekt.pk}/", {
                    "name": "  Gemeinsamer Name  ",
                }, format="json")

                self.assertEqual(antwort.status_code, 200)
                objekt.refresh_from_db()
                self.assertEqual(objekt.name, "Gemeinsamer Name")
                self.assertEqual(objekt.beschreibung, bisherige_beschreibung)

    def test_pflichtfelder_fehlen_oder_sind_leer(self):
        for url, objekt in self.referenzdaten:
            with self.subTest(url=url):
                antwort = self.client.post(url, {}, format="json")
                self.assertEqual(antwort.status_code, 400)
                self.assertEqual(set(antwort.data), {"name", "beschreibung"})
                self.assertEqual(antwort.data["name"][0].code, "required")
                self.assertEqual(antwort.data["beschreibung"][0].code, "required")

            for feld, leere_eingabe, fehlercode in (
                ("name", " \t ", "blank"),
                ("beschreibung", None, "null"),
            ):
                with self.subTest(url=url, feld=feld):
                    antwort = self.client.patch(f"{url}{objekt.pk}/", {
                        feld: leere_eingabe,
                    }, format="json")
                    self.assertEqual(antwort.status_code, 400)
                    self.assertEqual(set(antwort.data), {feld})
                    self.assertEqual(antwort.data[feld][0].code, fehlercode)

    def test_beschreibungsgrenze_beim_anlegen_und_bearbeiten(self):
        for url, _ in self.referenzdaten:
            with self.subTest(url=url):
                zu_lang = self.client.post(url, {
                    "name": "Neu", "beschreibung": "x" * 501,
                }, format="json")
                self.assertEqual(zu_lang.status_code, 400)
                self.assertEqual(zu_lang.data["beschreibung"][0].code, "max_length")

                angelegt = self.client.post(url, {
                    "name": "Neu", "beschreibung": "x" * 500,
                }, format="json")
                self.assertEqual(angelegt.status_code, 201)

                detail_url = f"{url}{angelegt.json()['id']}/"
                zu_lang = self.client.patch(detail_url, {"beschreibung": "y" * 501}, format="json")
                self.assertEqual(zu_lang.status_code, 400)
                self.assertEqual(zu_lang.data["beschreibung"][0].code, "max_length")
                self.assertEqual(self.client.get(detail_url).json()["beschreibung"], "x" * 500)

                bearbeitet = self.client.patch(detail_url, {"beschreibung": "y" * 500}, format="json")
                self.assertEqual(bearbeitet.status_code, 200)
                self.assertEqual(bearbeitet.json()["beschreibung"], "y" * 500)


MEDIA_TEST = tempfile.mkdtemp()   # Bilder der Tests landen hier, nicht in media/


@override_settings(MEDIA_ROOT=MEDIA_TEST)
class BildApiTest(MitTestdaten):
    """Ein Bild pro Exemplar, nur JPG/PNG, höchstens 200 kB. Upload als multipart/form-data."""
    URL = "/api/inventory/exemplare/"

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(MEDIA_TEST, ignore_errors=True)
        super().tearDownClass()

    def anlegen(self, bild):
        daten = exemplar(gegenstand=self.typ.id, standort=self.standort.id, inventarnummer="INV-B")
        daten["bild"] = bild
        return self.client.post(self.URL, daten, format="multipart")

    def test_anlegen_mit_png_201_und_bildadresse(self):
        r = self.anlegen(bilddatei())
        self.assertEqual(r.status_code, 201)
        self.assertIn("/media/exemplare/", r.json()["bild"])

    def test_anlegen_ohne_bild_bleibt_moeglich(self):
        r = self.client.post(self.URL, exemplar(gegenstand=self.typ.id, standort=self.standort.id,
                                                inventarnummer="INV-B"), format="json")
        self.assertEqual(r.status_code, 201)
        self.assertIsNone(r.json()["bild"])

    def test_gif_wird_abgelehnt(self):
        r = self.anlegen(bilddatei("foto.gif", "GIF"))
        self.assertEqual(r.status_code, 400)
        self.assertIn("JPG oder PNG", r.json()["bild"][0])

    def test_zu_grosses_bild_wird_abgelehnt(self):
        r = self.anlegen(bilddatei("gross.png", gross=True))
        self.assertEqual(r.status_code, 400)
        self.assertIn("200 kB", r.json()["bild"][0])

    def test_keine_bilddatei_wird_abgelehnt(self):
        r = self.anlegen(SimpleUploadedFile("text.png", b"kein Bild", content_type="image/png"))
        self.assertEqual(r.status_code, 400)
        self.assertIn("bild", r.json())

    def test_bild_ersetzen_und_entfernen(self):
        url = f"{self.URL}{self.e1.id}/"

        # Erstes Bild hochladen
        r = self.client.patch(
            url,
            {"bild": bilddatei("alt.jpg", "JPEG")},
            format="multipart"
        )
        self.assertEqual(r.status_code, 200)

        self.e1.refresh_from_db()
        storage = self.e1.bild.storage
        altes_bild = self.e1.bild.name
        self.assertTrue(storage.exists(altes_bild))

        # Bild ersetzen
        with self.captureOnCommitCallbacks(execute=True):
            r = self.client.patch(
                url,
                {"bild": bilddatei("neu.jpg", "JPEG")},
                format="multipart"
            )

        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["bild"].endswith(".jpg"))

        self.e1.refresh_from_db()
        neues_bild = self.e1.bild.name

        self.assertNotEqual(altes_bild, neues_bild)
        self.assertFalse(storage.exists(altes_bild))
        self.assertTrue(storage.exists(neues_bild))

        # Bild entfernen
        with self.captureOnCommitCallbacks(execute=True):
            r = self.client.patch(url, {"bild": None}, format="json")

        self.assertEqual(r.status_code, 200)
        self.assertIsNone(r.json()["bild"])
        self.assertFalse(storage.exists(neues_bild))


    def test_bild_bleibt_bei_fehlgeschlagenem_speichern_erhalten(self):
        url = f"{self.URL}{self.e1.id}/"

        # Vorhandenes Bild hochladen
        r = self.client.patch(
            url,
            {"bild": bilddatei("alt.jpg", "JPEG")},
            format="multipart"
        )
        self.assertEqual(r.status_code, 200)

        self.e1.refresh_from_db()
        storage = self.e1.bild.storage
        altes_bild = self.e1.bild.name

        dateien_vorher = set(storage.listdir("exemplare")[1])

        # Neue Bilddatei hochladen, aber gleichzeitig eine bereits
        # vergebene Inventarnummer verwenden.
        r = self.client.patch(
            url,
            {
                "bild": bilddatei("neu.jpg", "JPEG"),
                "inventarnummer": self.e2.inventarnummer
            },
            format="multipart"
        )

        self.assertEqual(r.status_code, 400)

        # Altes Bild muss weiterhin vorhanden sein
        self.e1.refresh_from_db()
        self.assertEqual(self.e1.bild.name, altes_bild)
        self.assertTrue(storage.exists(altes_bild))

        # Das fehlgeschlagene neue Bild darf nicht übrig bleiben
        dateien_nachher = set(storage.listdir("exemplare")[1])
        self.assertEqual(dateien_vorher, dateien_nachher)

    def test_loeschen_eines_exemplars_entfernt_auch_bilddatei(self):
        url = f"{self.URL}{self.e1.id}/"

        # Bild hochladen
        r = self.client.patch(
            url,
            {"bild": bilddatei("loeschen.jpg", "JPEG")},
            format="multipart"
        )
        self.assertEqual(r.status_code, 200)

        self.e1.refresh_from_db()
        storage = self.e1.bild.storage
        bildname = self.e1.bild.name

        self.assertTrue(storage.exists(bildname))

        # Exemplar löschen und Commit-Callback ausführen
        with self.captureOnCommitCallbacks(execute=True):
            r = self.client.delete(url)

        self.assertEqual(r.status_code, 204)
        self.assertFalse(storage.exists(bildname))


# =============================================================================
# 3. Service/Infrastruktur – was über die Schnittstelle nicht sichtbar ist
# =============================================================================

class ServiceTest(MitTestdaten):

    def test_typ_anlegen_nimmt_alles_zurueck_wenn_exemplar_scheitert(self):
        """Doppelte Inventarnummer im Exemplar → auch der Typ wird nicht gespeichert."""
        with self.assertRaises(RegelVerstoss):
            typen.anlegen(self.typ_daten(exemplare=[
                {"standort": self.standort.id, "inventarnummer": "INV-1", "zustand": "gut",
                 "verfuegbarkeitsstatus": "verfuegbar"}]), organisation_id=self.org.id,)
        self.assertFalse(Gegenstandstyp.objects.filter(name="Beamer").exists())

    def test_typ_organisation_kommt_vom_service(self):
        self.assertEqual(typen.anlegen(self.typ_daten(), organisation_id=self.org.id,).organisation, self.org)

    def test_protect_als_letzte_absicherung(self):
        """Übersieht die Domäne die Anfrage (hier per mock abgeschaltet),
        verhindert PROTECT das Löschen trotzdem."""
        self.anfrage_anlegen()
        with mock.patch("inventory.service.typen.regeln.pruefe_typ_loeschung"):
            with self.assertRaises(RegelVerstoss):
                typen.loeschen(self.typ.id)
        self.assertTrue(Gegenstandstyp.objects.filter(id=self.typ.id).exists())
        
    def test_archivierte_kategorie_wird_beim_anlegen_eines_typs_abgelehnt(self):
        self.kategorie.is_archiviert = True
        self.kategorie.save(update_fields=["is_archiviert"])

        with self.assertRaises(RegelVerstoss) as fall:
            typen.anlegen(
                self.typ_daten(),
                organisation_id=self.org.id,
            )

        self.assertIn("kategorie", fall.exception.feldfehler)
        self.assertFalse(
            Gegenstandstyp.objects.filter(name="Beamer").exists()
        )

    def test_archivierter_standort_wird_beim_anlegen_eines_typs_abgelehnt(self):
        self.standort.is_archiviert = True
        self.standort.save(update_fields=["is_archiviert"])

        with self.assertRaises(RegelVerstoss) as fall:
            typen.anlegen(
                self.typ_daten(),
                organisation_id=self.org.id,
            )

        exemplar_fehler = fall.exception.feldfehler["exemplare"][0]
        self.assertIn("standort", exemplar_fehler)
        self.assertFalse(
            Gegenstandstyp.objects.filter(name="Beamer").exists()
        )

    def test_bestehender_typ_mit_archivierter_kategorie_bleibt_bearbeitbar(self):
        self.kategorie.is_archiviert = True
        self.kategorie.save(update_fields=["is_archiviert"])

        aktualisierter_typ = typen.bearbeiten(
            self.typ.id,
            {"name": "Laptop aktualisiert", "kategorie": self.kategorie.id},
        )

        self.assertEqual(aktualisierter_typ.kategorie_id, self.kategorie.id)
        self.assertEqual(aktualisierter_typ.name, "Laptop aktualisiert")

        andere_kategorie = Kategorie.objects.create(
            organisation=self.org, name="Andere", beschreibung="Andere Kategorie",
            is_archiviert=True,
        )
        with self.assertRaises(RegelVerstoss) as fall:
            typen.bearbeiten(self.typ.id, {"kategorie": andere_kategorie.id})
        self.assertIn("kategorie", fall.exception.feldfehler)

    def test_archivierter_standort_wird_beim_neuen_exemplar_abgelehnt(self):
        self.standort.is_archiviert = True
        self.standort.save(update_fields=["is_archiviert"])

        with self.assertRaises(RegelVerstoss) as fall:
            exemplare.standort_laden(
                self.standort.id,
                self.org.id,
            )

        self.assertIn("standort", fall.exception.feldfehler)

class ReferenzdatenServiceTest(MitTestdaten):

    def test_kategorie_duplikat_in_der_organisation_wird_abgelehnt(self):
        with self.assertRaises(RegelVerstoss) as fall:
            kategorien.anlegen(
                {
                    "name": self.kategorie.name,
                    "beschreibung": "Noch eine Beschreibung",
                },
                organisation_id=self.org.id,
            )

        self.assertIn("name", fall.exception.feldfehler)
        self.assertEqual(
            Kategorie.objects.filter(
                organisation=self.org,
                name=self.kategorie.name,
            ).count(),
            1,
        )

    def test_standort_duplikat_in_der_organisation_wird_abgelehnt(self):
        with self.assertRaises(RegelVerstoss) as fall:
            standorte.anlegen(
                {
                    "name": self.standort.name,
                    "beschreibung": "Noch eine Beschreibung",
                },
                organisation_id=self.org.id,
            )

        self.assertIn("name", fall.exception.feldfehler)
        self.assertEqual(
            Standort.objects.filter(
                organisation=self.org,
                name=self.standort.name,
            ).count(),
            1,
        )

    def test_verwendete_kategorie_wird_archiviert(self):
        ergebnis = kategorien.loeschen(
            self.kategorie.id,
            organisation_id=self.org.id,
        )

        self.assertEqual(ergebnis, "archiviert")
        self.kategorie.refresh_from_db()
        self.typ.refresh_from_db()

        self.assertTrue(self.kategorie.is_archiviert)
        self.assertEqual(self.typ.kategorie_id, self.kategorie.id)

    def test_unbenutzte_kategorie_wird_endgueltig_geloescht(self):
        kategorie = Kategorie.objects.create(
            organisation=self.org,
            name="Unbenutzte Kategorie",
            beschreibung="Wird nicht verwendet",
        )

        ergebnis = kategorien.loeschen(
            kategorie.id,
            organisation_id=self.org.id,
        )

        self.assertEqual(ergebnis, "geloescht")
        self.assertFalse(Kategorie.objects.filter(pk=kategorie.id).exists())

    def test_verwendeter_standort_wird_archiviert(self):
        ergebnis = standorte.loeschen(
            self.standort.id,
            organisation_id=self.org.id,
        )

        self.assertEqual(ergebnis, "archiviert")
        self.standort.refresh_from_db()
        self.e1.refresh_from_db()

        self.assertTrue(self.standort.is_archiviert)
        self.assertEqual(self.e1.standort_id, self.standort.id)

    def test_unbenutzter_standort_wird_endgueltig_geloescht(self):
        standort = Standort.objects.create(
            organisation=self.org,
            name="Unbenutzter Standort",
            beschreibung="Wird nicht verwendet",
        )

        ergebnis = standorte.loeschen(
            standort.id,
            organisation_id=self.org.id,
        )

        self.assertEqual(ergebnis, "geloescht")
        self.assertFalse(Standort.objects.filter(pk=standort.id).exists())

    def test_kategorie_aus_fremder_organisation_wird_nicht_geloescht(self):
        kategorie = Kategorie.objects.create(
            organisation=self.org2,
            name="Fremde Kategorie",
            beschreibung="Gehört einer anderen Organisation",
        )

        ergebnis = kategorien.loeschen(
            kategorie.id,
            organisation_id=self.org.id,
        )

        self.assertIsNone(ergebnis)
        self.assertTrue(Kategorie.objects.filter(pk=kategorie.id).exists())

class CategoryRepositoryTest(MitTestdaten):

    def test_liste_nur_fuer_angegebene_organisation(self):
        fremde_kategorie = Kategorie.objects.create(
            organisation=self.org2,
            name="Andere Technik",
            beschreibung="Kategorie der zweiten Organisation",
        )

        ids = list(
            category_repository
            .alle_fuer_organisation(self.org.id)
            .values_list("id", flat=True)
        )

        self.assertIn(self.kategorie.id, ids)
        self.assertNotIn(fremde_kategorie.id, ids)

    def test_fremde_kategorie_wird_nicht_geladen(self):
        fremde_kategorie = Kategorie.objects.create(
            organisation=self.org2,
            name="Fremd",
            beschreibung="Gehört einer anderen Organisation",
        )

        self.assertIsNone(
            category_repository.hole_fuer_organisation(
                fremde_kategorie.id,
                self.org.id,
            )
        )

    def test_aktualisieren_erhaelt_id_organisation_und_typzuordnung(self):
        kategorie_id = self.kategorie.id

        aktualisiert = category_repository.aktualisieren(
            self.kategorie,
            {
                "name": "Technik aktualisiert",
                "beschreibung": "Neue Beschreibung",
            },
        )

        self.typ.refresh_from_db()
        aktualisiert.refresh_from_db()

        self.assertEqual(aktualisiert.id, kategorie_id)
        self.assertEqual(aktualisiert.organisation_id, self.org.id)
        self.assertEqual(self.typ.kategorie_id, kategorie_id)

    def test_archivierter_eintrag_nur_mit_option_auffindbar(self):
        self.kategorie.is_archiviert = True
        self.kategorie.save(update_fields=["is_archiviert"])

        self.assertIsNotNone(
            category_repository.hole_fuer_organisation(
                self.kategorie.id,
                self.org.id,
            )
        )
        self.assertIsNone(
            category_repository.hole_fuer_organisation(
                self.kategorie.id,
                self.org.id,
                include_archivierte=False,
            )
        )

    def test_archivierte_kategorie_bleibt_in_verwaltungsliste_sichtbar(self):
        self.kategorie.is_archiviert = True
        self.kategorie.save(update_fields=["is_archiviert"])

        ids = list(
            category_repository
            .alle_fuer_organisation(self.org.id)
            .values_list("id", flat=True)
        )

        self.assertIn(self.kategorie.id, ids)

    def test_archivierte_kategorie_kann_fuer_neue_zuordnung_ausgeschlossen_werden(self):
        self.kategorie.is_archiviert = True
        self.kategorie.save(update_fields=["is_archiviert"])

        self.assertIsNone(
            category_repository.hole_fuer_organisation(
                self.kategorie.id,
                self.org.id,
                include_archivierte=False,
            )
        )

    def test_archivierte_kategorie_bleibt_fuer_bearbeitung_auffindbar(self):
        self.kategorie.is_archiviert = True
        self.kategorie.save(update_fields=["is_archiviert"])

        geladene_kategorie = category_repository.hole_fuer_organisation(
            self.kategorie.id,
            self.org.id,
        )

        self.assertIsNotNone(geladene_kategorie)


class LocationRepositoryTest(MitTestdaten):

    def test_liste_nur_fuer_angegebene_organisation(self):
        fremder_standort = Standort.objects.create(
            organisation=self.org2,
            name="Fremder Standort",
            beschreibung="Gehört einer anderen Organisation",
        )

        ids = list(
            location_repository
            .alle_fuer_organisation(self.org.id)
            .values_list("id", flat=True)
        )

        self.assertIn(self.standort.id, ids)
        self.assertNotIn(fremder_standort.id, ids)

    def test_fremder_standort_wird_nicht_geladen(self):
        fremder_standort = Standort.objects.create(
            organisation=self.org2,
            name="Fremd",
            beschreibung="Gehört einer anderen Organisation",
        )

        self.assertIsNone(
            location_repository.hole_fuer_organisation(
                fremder_standort.id,
                self.org.id,
            )
        )

    def test_aktualisieren_erhaelt_id_organisation_und_exemplarzuordnung(self):
        standort_id = self.standort.id

        aktualisiert = location_repository.aktualisieren(
            self.standort,
            {
                "name": "Standort aktualisiert",
                "beschreibung": "Neue Beschreibung",
            },
        )

        self.e1.refresh_from_db()
        aktualisiert.refresh_from_db()

        self.assertEqual(aktualisiert.id, standort_id)
        self.assertEqual(aktualisiert.organisation_id, self.org.id)
        self.assertEqual(self.e1.standort_id, standort_id)

    def test_archivierter_eintrag_nur_mit_option_auffindbar(self):
        self.standort.is_archiviert = True
        self.standort.save(update_fields=["is_archiviert"])

        self.assertIsNotNone(
            location_repository.hole_fuer_organisation(
                self.standort.id,
                self.org.id,
            )
        )
        self.assertIsNone(
            location_repository.hole_fuer_organisation(
                self.standort.id,
                self.org.id,
                include_archivierte=False,
            )
        )

    def test_archivierter_standort_bleibt_in_verwaltungsliste_sichtbar(self):
        self.standort.is_archiviert = True
        self.standort.save(update_fields=["is_archiviert"])

        ids = list(
            location_repository
            .alle_fuer_organisation(self.org.id)
            .values_list("id", flat=True)
        )

        self.assertIn(self.standort.id, ids)

    def test_archivierter_standort_kann_fuer_neue_zuordnung_ausgeschlossen_werden(self):
        self.standort.is_archiviert = True
        self.standort.save(update_fields=["is_archiviert"])

        self.assertIsNone(
            location_repository.hole_fuer_organisation(
                self.standort.id,
                self.org.id,
                include_archivierte=False,
            )
        )

    def test_archivierter_standort_bleibt_fuer_bearbeitung_auffindbar(self):
        self.standort.is_archiviert = True
        self.standort.save(update_fields=["is_archiviert"])

        geladener_standort = location_repository.hole_fuer_organisation(
            self.standort.id,
            self.org.id,
        )

        self.assertIsNotNone(geladener_standort)


# =============================================================================
# 4. Admin – zweiter Schreibweg, gleiche Regeln
# =============================================================================

class AdminTest(MitTestdaten):

    def setUp(self):
        super().setUp()
        User.objects.create_superuser("admin", "a@a.de", "pw")
        self.client.login(username="admin", password="pw")

    def test_typ_mit_archivierter_kategorie_bearbeiten(self):
        self.kategorie.is_archiviert = True
        self.kategorie.save(update_fields=["is_archiviert"])
        antwort = self.client.post(f"/admin/inventory/gegenstandstyp/{self.typ.id}/change/", {
            "name": "Laptop aktualisiert",
            "beschreibung": self.typ.beschreibung,
            "kategorie": self.kategorie.id,
            "maximale_ausleihzeit": self.typ.maximale_ausleihzeit,
        })

        self.assertEqual(antwort.status_code, 302)
        self.typ.refresh_from_db()
        self.assertEqual(self.typ.name, "Laptop aktualisiert")
        self.assertEqual(self.typ.kategorie_id, self.kategorie.id)

    def test_anlegen_defekt_verfuegbar_abgelehnt(self):
        self.client.post("/admin/inventory/gegenstandsexemplar/add/",
                         exemplar(gegenstand=self.typ.id, standort=self.standort.id, inventarnummer="INV-3", zustand="defekt"))
        self.assertFalse(Gegenstandsexemplar.objects.filter(inventarnummer="INV-3").exists())

    def test_letztes_exemplar_nicht_loeschbar(self):
        self.client.post(f"/admin/inventory/gegenstandsexemplar/{self.e1.id}/delete/", {"post": "yes"})
        self.client.post(f"/admin/inventory/gegenstandsexemplar/{self.e2.id}/delete/", {"post": "yes"})
        self.assertFalse(Gegenstandsexemplar.objects.filter(id=self.e1.id).exists())   # gelöscht
        self.assertTrue(Gegenstandsexemplar.objects.filter(id=self.e2.id).exists())    # bleibt
        
    def _admin_aktion_ausfuehren(self, url, objekt_id):
        daten = {"action": "loeschen_oder_archivieren", "_selected_action": [objekt_id]}
        vorschau = self.client.post(url, {**daten, "index": "0"})
        self.assertEqual(vorschau.status_code, 200)
        return self.client.post(url, {
            **daten, "bestaetigen": "1", "vorschau": vorschau.context["vorschau"],
        })

    def test_sammelaktion_prueft_berechtigungen_auch_bei_bestaetigung(self):
        leser = User.objects.create_user("leser", is_staff=True)
        verwalter = User.objects.create_user("verwalter", is_staff=True)
        for benutzt in (self.kategorie, self.standort):
            model = type(benutzt)
            name = model._meta.model_name
            url = f"/admin/inventory/{name}/"
            with self.subTest(model=name):
                rechte = Permission.objects.filter(content_type__app_label="inventory")
                leser.user_permissions.add(rechte.get(codename=f"view_{name}"))
                verwalter.user_permissions.add(*rechte.filter(
                    codename__in=[f"change_{name}", f"delete_{name}"],
                ))
                frei = model.objects.create(
                    organisation=self.org, name="Unbenutzt", beschreibung="Test",
                )
                daten = {
                    "action": "loeschen_oder_archivieren",
                    "_selected_action": [benutzt.pk, frei.pk],
                }

                self.client.force_login(leser)
                self.assertNotContains(self.client.get(url), 'value="loeschen_oder_archivieren"')
                abgelehnt = self.client.post(url, {**daten, "index": "0"})
                self.assertTemplateNotUsed(abgelehnt, "admin/inventory/entfernung_bestaetigen.html")

                self.client.force_login(verwalter)
                self.assertContains(self.client.get(url), 'value="loeschen_oder_archivieren"')
                vorschau = self.client.post(url, {**daten, "index": "0"})
                self.assertEqual(vorschau.status_code, 200)
                daten.update(bestaetigen="1", vorschau=vorschau.context["vorschau"])

                self.client.force_login(leser)
                self.client.post(url, daten)
                benutzt.refresh_from_db()
                self.assertFalse(benutzt.is_archiviert)
                self.assertTrue(model.objects.filter(pk=frei.pk).exists())

                self.client.force_login(verwalter)
                self.assertEqual(self.client.post(url, daten).status_code, 302)
                benutzt.refresh_from_db()
                self.assertTrue(benutzt.is_archiviert)
                self.assertFalse(model.objects.filter(pk=frei.pk).exists())

    def test_vorschau_abbrechen_und_geaenderte_verwendung(self):
        for url, benutzt, zuordnung, feld in (
            ("/admin/inventory/kategorie/", self.kategorie, self.typ, "kategorie"),
            ("/admin/inventory/standort/", self.standort, self.e1, "standort"),
        ):
            with self.subTest(url=url):
                frei = type(benutzt).objects.create(
                    organisation=self.org, name="Unbenutzt", beschreibung="Test",
                )
                daten = {
                    "action": "loeschen_oder_archivieren",
                    "_selected_action": [benutzt.pk, frei.pk],
                }
                vorschau = self.client.post(url, {**daten, "index": "0"})
                self.assertEqual(vorschau.context["archivieren"], [benutzt.name])
                self.assertEqual(vorschau.context["loeschen"], [frei.name])
                self.assertContains(vorschau, "endgültig gelöscht")
                self.assertContains(vorschau, f'href="{url}" class="button">Abbrechen</a>')
                self.assertContains(self.client.get(url), "Aktiv")
                benutzt.refresh_from_db()
                frei.refresh_from_db()
                self.assertFalse(benutzt.is_archiviert)
                self.assertFalse(frei.is_archiviert)

                setattr(zuordnung, feld, frei)
                zuordnung.save(update_fields=[feld])
                daten.update(bestaetigen="1", vorschau=vorschau.context["vorschau"])
                erneut = self.client.post(url, daten)
                self.assertEqual(erneut.status_code, 200)
                self.assertTrue(erneut.context["geaendert"])
                self.assertIn(frei.name, erneut.context["archivieren"])
                frei.refresh_from_db()
                benutzt.refresh_from_db()
                self.assertFalse(frei.is_archiviert)
                self.assertFalse(benutzt.is_archiviert)

                daten["vorschau"] = erneut.context["vorschau"]
                self.assertEqual(self.client.post(url, daten).status_code, 302)
                frei.refresh_from_db()
                self.assertTrue(frei.is_archiviert)
                self.assertContains(self.client.get(url), "Archiviert")

    def test_kategorie_admin_aktion_archiviert_verwendete_kategorie(self):
        response = self._admin_aktion_ausfuehren(
            "/admin/inventory/kategorie/",
            self.kategorie.id,
        )

        self.assertEqual(response.status_code, 302)
        self.kategorie.refresh_from_db()
        self.typ.refresh_from_db()

        self.assertTrue(self.kategorie.is_archiviert)
        self.assertEqual(self.typ.kategorie_id, self.kategorie.id)

    def test_kategorie_admin_aktion_loescht_unbenutzte_kategorie(self):
        kategorie = Kategorie.objects.create(
            organisation=self.org,
            name="Unbenutzt",
            beschreibung="Wird nicht verwendet",
        )

        response = self._admin_aktion_ausfuehren(
            "/admin/inventory/kategorie/",
            kategorie.id,
        )

        self.assertEqual(response.status_code, 302)
        self.assertFalse(Kategorie.objects.filter(pk=kategorie.id).exists())

    def test_standort_admin_aktion_archiviert_verwendeten_standort(self):
        response = self._admin_aktion_ausfuehren(
            "/admin/inventory/standort/",
            self.standort.id,
        )

        self.assertEqual(response.status_code, 302)
        self.standort.refresh_from_db()
        self.e1.refresh_from_db()

        self.assertTrue(self.standort.is_archiviert)
        self.assertEqual(self.e1.standort_id, self.standort.id)

    def test_standort_admin_aktion_loescht_unbenutzten_standort(self):
        standort = Standort.objects.create(
            organisation=self.org,
            name="Unbenutzt",
            beschreibung="Wird nicht verwendet",
        )

        response = self._admin_aktion_ausfuehren(
            "/admin/inventory/standort/",
            standort.id,
        )

        self.assertEqual(response.status_code, 302)
        self.assertFalse(Standort.objects.filter(pk=standort.id).exists())