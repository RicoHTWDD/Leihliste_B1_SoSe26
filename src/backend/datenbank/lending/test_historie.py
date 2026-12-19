"""
Modultests für Issue #41 – Persönliche Ausleihhistorie anzeigen

Getestet werden die Regeln aus lending/domaene/historie.py, ohne Datenbank.
Die Tests sind nach den Akzeptanzkriterien (AK) sortiert.

Ausführen:   docker compose exec backend python manage.py test lending.test_historie
"""
from datetime import date
from types import SimpleNamespace

from django.test import SimpleTestCase

from lending.domaene import historie


def ausleihe(**abweichungen):
    """Eine Beispiel-Ausleihe (noch nicht zurückgegeben).
    Einzelne Werte kann man überschreiben."""
    daten = {
        "id": 1,
        "nutzer_id": 1,
        "gegenstand_name": "Laptop",
        "ausleihdatum": date(2026, 12, 1),
        "faelligkeitsdatum": date(2026, 12, 15),
        "tatsaechliches_rueckgabedatum": None,
        "ausleihstatus": "aktiv",
    }
    daten.update(abweichungen)
    return SimpleNamespace(**daten)


def zurueckgegeben(**abweichungen):
    """Eine Beispiel-Ausleihe, die schon zurück ist."""
    daten = {"tatsaechliches_rueckgabedatum": date(2026, 12, 10),
             "ausleihstatus": "zurueckgegeben"}
    daten.update(abweichungen)
    return ausleihe(**daten)


def storniert(**abweichungen):
    """Eine stornierte Ausleihe: kein Rückgabedatum, Status storniert."""
    daten = {"ausleihstatus": "storniert"}
    daten.update(abweichungen)
    return ausleihe(**daten)


def ids(liste):
    return [a.id for a in liste]


# AK 1 – nur eigene Ausleihen

class EigeneAusleihenTest(SimpleTestCase):

    def test_nur_ausleihen_des_nutzers(self):
        alle = [ausleihe(id=1, nutzer_id=1),
                ausleihe(id=2, nutzer_id=2),
                ausleihe(id=3, nutzer_id=1)]
        self.assertEqual(ids(historie.eigene_ausleihen(alle, 1)), [1, 3])

    def test_nutzer_ohne_ausleihen_bekommt_leere_liste(self):
        alle = [ausleihe(id=1, nutzer_id=2)]
        self.assertEqual(historie.eigene_ausleihen(alle, 1), [])

    def test_historie_enthaelt_nichts_von_anderen(self):
        alle = [ausleihe(id=1, nutzer_id=1),
                zurueckgegeben(id=2, nutzer_id=1),
                ausleihe(id=3, nutzer_id=2),
                zurueckgegeben(id=4, nutzer_id=2)]
        h = historie.historie(alle, 1)
        self.assertEqual(ids(h["aktuelle"]), [1])
        self.assertEqual(ids(h["vergangene"]), [2])


# AK 2 und 3 – aktuell oder vergangen

class EinteilungTest(SimpleTestCase):

    def test_ohne_rueckgabedatum_ist_aktuell(self):
        self.assertTrue(historie.ist_aktuell(ausleihe()))

    def test_mit_rueckgabedatum_ist_nicht_aktuell(self):
        self.assertFalse(historie.ist_aktuell(zurueckgegeben()))

    def test_aktuelle_liste_hat_keine_zurueckgegebenen(self):
        alle = [ausleihe(id=1), zurueckgegeben(id=2)]
        self.assertEqual(ids(historie.aktuelle_ausleihen(alle)), [1])

    def test_vergangene_liste_hat_keine_laufenden(self):
        alle = [ausleihe(id=1), zurueckgegeben(id=2)]
        self.assertEqual(ids(historie.vergangene_ausleihen(alle)), [2])

    def test_jede_ausleihe_steht_in_genau_einem_bereich(self):
        alle = [ausleihe(id=1), zurueckgegeben(id=2), ausleihe(id=3)]
        h = historie.historie(alle, 1)
        self.assertEqual(sorted(ids(h["aktuelle"]) + ids(h["vergangene"])), [1, 2, 3])

    def test_ueberfaellige_ausleihe_bleibt_aktuell(self):
        # Enddatum ist vorbei, aber es gibt noch kein Rückgabedatum
        a = ausleihe(faelligkeitsdatum=date(2026, 11, 1))
        self.assertTrue(historie.ist_aktuell(a))

    def test_stornierte_ausleihe_ist_nicht_aktuell(self):
        self.assertFalse(historie.ist_aktuell(storniert()))

    def test_stornierte_steht_unter_vergangene(self):
        alle = [ausleihe(id=1), storniert(id=2)]
        h = historie.historie(alle, 1)
        self.assertEqual(ids(h["aktuelle"]), [1])
        self.assertEqual(ids(h["vergangene"]), [2])


class UeberfaelligTest(SimpleTestCase):

    def test_enddatum_gestern_ist_ueberfaellig(self):
        a = ausleihe(faelligkeitsdatum=date(2026, 12, 9))
        self.assertTrue(historie.ist_ueberfaellig(a, date(2026, 12, 10)))

    def test_enddatum_heute_ist_noch_nicht_ueberfaellig(self):
        a = ausleihe(faelligkeitsdatum=date(2026, 12, 10))
        self.assertFalse(historie.ist_ueberfaellig(a, date(2026, 12, 10)))

    def test_zurueckgegeben_ist_nie_ueberfaellig(self):
        a = zurueckgegeben(faelligkeitsdatum=date(2026, 11, 1))
        self.assertFalse(historie.ist_ueberfaellig(a, date(2026, 12, 10)))

    def test_stornierte_ist_nie_ueberfaellig(self):
        a = storniert(faelligkeitsdatum=date(2026, 11, 1))
        self.assertFalse(historie.ist_ueberfaellig(a, date(2026, 12, 10)))


# AK 7 und 8 – Sortierung

class SortierungTest(SimpleTestCase):

    def test_aktuelle_nach_enddatum_aufsteigend(self):
        alle = [ausleihe(id=1, faelligkeitsdatum=date(2026, 12, 20)),
                ausleihe(id=2, faelligkeitsdatum=date(2026, 12, 5)),
                ausleihe(id=3, faelligkeitsdatum=date(2026, 12, 12))]
        self.assertEqual(ids(historie.aktuelle_ausleihen(alle)), [2, 3, 1])

    def test_vergangene_nach_rueckgabedatum_absteigend(self):
        alle = [zurueckgegeben(id=1, tatsaechliches_rueckgabedatum=date(2026, 12, 3)),
                zurueckgegeben(id=2, tatsaechliches_rueckgabedatum=date(2026, 12, 9)),
                zurueckgegeben(id=3, tatsaechliches_rueckgabedatum=date(2026, 12, 6))]
        self.assertEqual(ids(historie.vergangene_ausleihen(alle)), [2, 3, 1])

    def test_gleiches_enddatum_gleiche_reihenfolge(self):
        # egal in welcher Reihenfolge die Liste reinkommt
        a1 = ausleihe(id=1, faelligkeitsdatum=date(2026, 12, 15))
        a2 = ausleihe(id=2, faelligkeitsdatum=date(2026, 12, 15))
        self.assertEqual(ids(historie.aktuelle_ausleihen([a2, a1])), [1, 2])
        self.assertEqual(ids(historie.aktuelle_ausleihen([a1, a2])), [1, 2])

    def test_gleiches_rueckgabedatum_gleiche_reihenfolge(self):
        a1 = zurueckgegeben(id=1)
        a2 = zurueckgegeben(id=2)
        self.assertEqual(ids(historie.vergangene_ausleihen([a2, a1])), [1, 2])
        self.assertEqual(ids(historie.vergangene_ausleihen([a1, a2])), [1, 2])

    def test_stornierte_stehen_am_ende_der_vergangenen(self):
        alle = [storniert(id=1),
                zurueckgegeben(id=2, tatsaechliches_rueckgabedatum=date(2026, 12, 3)),
                zurueckgegeben(id=3, tatsaechliches_rueckgabedatum=date(2026, 12, 9))]
        self.assertEqual(ids(historie.vergangene_ausleihen(alle)), [3, 2, 1])

    def test_mehrere_stornierte_gleiche_reihenfolge(self):
        s1 = storniert(id=1)
        s2 = storniert(id=2)
        self.assertEqual(ids(historie.vergangene_ausleihen([s2, s1])), [1, 2])

    def test_eingabeliste_wird_nicht_veraendert(self):
        alle = [ausleihe(id=1, faelligkeitsdatum=date(2026, 12, 20)),
                ausleihe(id=2, faelligkeitsdatum=date(2026, 12, 5))]
        historie.aktuelle_ausleihen(alle)
        self.assertEqual(ids(alle), [1, 2])


# AK 9 und 10 – Hinweis bei leerem Bereich

class HinweisTest(SimpleTestCase):

    def test_keine_aktuellen_gibt_hinweis(self):
        self.assertEqual(historie.hinweis_wenn_leer("aktuelle", []),
                         historie.HINWEIS_KEINE_AKTUELLEN)

    def test_keine_vergangenen_gibt_hinweis(self):
        self.assertEqual(historie.hinweis_wenn_leer("vergangene", []),
                         historie.HINWEIS_KEINE_VERGANGENEN)

    def test_mit_ausleihen_kein_hinweis(self):
        self.assertIsNone(historie.hinweis_wenn_leer("aktuelle", [ausleihe()]))
        self.assertIsNone(historie.hinweis_wenn_leer("vergangene", [zurueckgegeben()]))

    def test_nur_stornierte_zaehlt_als_vergangene_ausleihe(self):
        # Nina hat nur eine stornierte Ausleihe: der Bereich ist nicht leer
        h = historie.historie([storniert(id=1)], 1)
        self.assertIsNone(historie.hinweis_wenn_leer("vergangene", h["vergangene"]))
        self.assertEqual(historie.hinweis_wenn_leer("aktuelle", h["aktuelle"]),
                         historie.HINWEIS_KEINE_AKTUELLEN)

    def test_nur_ein_bereich_leer(self):
        # Nina hat eine laufende Ausleihe, aber noch nichts zurückgegeben
        h = historie.historie([ausleihe(id=1)], 1)
        self.assertIsNone(historie.hinweis_wenn_leer("aktuelle", h["aktuelle"]))
        self.assertEqual(historie.hinweis_wenn_leer("vergangene", h["vergangene"]),
                         historie.HINWEIS_KEINE_VERGANGENEN)


# AK 4, 5 und 6 – angezeigte Angaben

class AnzeigeTest(SimpleTestCase):

    def test_aktuelle_hat_die_pflichtangaben(self):
        angaben = historie.fuer_anzeige(ausleihe())
        self.assertEqual(angaben["bezeichnung"], "Laptop")
        self.assertEqual(angaben["ausleihdatum"], date(2026, 12, 1))
        self.assertEqual(angaben["enddatum"], date(2026, 12, 15))
        self.assertEqual(angaben["status"], "aktiv")

    def test_aktuelle_hat_kein_rueckgabedatum(self):
        self.assertNotIn("rueckgabedatum", historie.fuer_anzeige(ausleihe()))

    def test_vergangene_hat_zusaetzlich_das_rueckgabedatum(self):
        angaben = historie.fuer_anzeige(zurueckgegeben())
        self.assertEqual(angaben["rueckgabedatum"], date(2026, 12, 10))
        self.assertEqual(angaben["bezeichnung"], "Laptop")

    def test_stornierte_zeigt_status_aber_kein_rueckgabedatum(self):
        angaben = historie.fuer_anzeige(storniert())
        self.assertEqual(angaben["status"], "storniert")
        self.assertEqual(angaben["bezeichnung"], "Laptop")
        self.assertNotIn("rueckgabedatum", angaben)

    def test_zustand_vorher_und_nachher_wenn_hinterlegt(self):
        a = zurueckgegeben(zustand_vorher="gut", zustand_nachher="beschaedigt")
        angaben = historie.fuer_anzeige(a)
        self.assertEqual(angaben["zustand_vorher"], "gut")
        self.assertEqual(angaben["zustand_nachher"], "beschaedigt")

    def test_ohne_zustand_kein_fehler_und_keine_felder(self):
        angaben = historie.fuer_anzeige(zurueckgegeben())
        self.assertNotIn("zustand_vorher", angaben)
        self.assertNotIn("zustand_nachher", angaben)

    def test_nur_ein_zustand_hinterlegt(self):
        angaben = historie.fuer_anzeige(zurueckgegeben(zustand_vorher="gut", zustand_nachher=None))
        self.assertEqual(angaben["zustand_vorher"], "gut")
        self.assertNotIn("zustand_nachher", angaben)
