"""
Domäne: Ausleihhistorie (#41)

Hier stehen nur die Regeln, noch ohne Datenbank und ohne HTTP.
Die Funktionen bekommen eine Liste von Ausleihen und geben eine Liste zurück.

Eine "Ausleihe" ist hier irgendein Objekt mit diesen Feldern
(Namen wie in docs/technical/datenbankmodell.adoc):
  id, nutzer_id, gegenstand_name, ausleihdatum, faelligkeitsdatum,
  tatsaechliches_rueckgabedatum (None = noch nicht zurückgegeben),
  ausleihstatus, zustand_vorher und zustand_nachher (beide dürfen fehlen)

Regeln (Akzeptanzkriterien #41):
- AK 1      nur Ausleihen des angemeldeten Nutzers
- AK 2, 3   ohne Rückgabedatum = aktuell, mit Rückgabedatum = vergangen
- Storniert  stornierte Ausleihen stehen unter "Vergangene Ausleihen"
             (Antwort vom Team, Vorschlag aus der Frage zu #41)
- AK 4-6    welche Angaben angezeigt werden
- AK 7      aktuelle: nach Enddatum aufsteigend
- AK 8      vergangene: nach Rückgabedatum absteigend
- AK 9, 10  Hinweis, wenn ein Bereich leer ist

Eine stornierte Ausleihe hat kein Rückgabedatum. Deshalb sortieren wir sie
in der Liste der vergangenen Ausleihen ans Ende.
"""

HINWEIS_KEINE_AKTUELLEN = "Du hast aktuell keine Ausleihen."
HINWEIS_KEINE_VERGANGENEN = "Du hast bisher keine Gegenstände zurückgegeben."


def ist_aktuell(ausleihe):
    # Storniert war nie wirklich draußen, das gehört zu den vergangenen.
    if ausleihe.ausleihstatus == "storniert":
        return False
    # Kein Rückgabedatum heißt: der Gegenstand ist noch draußen.
    return ausleihe.tatsaechliches_rueckgabedatum is None


def ist_ueberfaellig(ausleihe, heute):
    # Überfällig = noch nicht zurück und das Enddatum ist schon vorbei.
    # Am Enddatum selbst ist es noch nicht überfällig.
    return ist_aktuell(ausleihe) and ausleihe.faelligkeitsdatum < heute


def eigene_ausleihen(ausleihen, nutzer_id):
    return [a for a in ausleihen if a.nutzer_id == nutzer_id]


def aktuelle_ausleihen(ausleihen):
    aktuelle = [a for a in ausleihen if ist_aktuell(a)]
    # Bei gleichem Datum nach id, damit die Reihenfolge immer gleich ist.
    return sorted(aktuelle, key=lambda a: (a.faelligkeitsdatum, a.id))


def vergangene_ausleihen(ausleihen):
    vergangene = [a for a in ausleihen if not ist_aktuell(a)]
    # Stornierte haben kein Rückgabedatum, die kommen ans Ende.
    zurueck = [a for a in vergangene if a.tatsaechliches_rueckgabedatum is not None]
    storniert = [a for a in vergangene if a.tatsaechliches_rueckgabedatum is None]

    # Neuestes Rückgabedatum zuerst. Bei Gleichstand: kleinere id zuerst.
    zurueck.sort(key=lambda a: a.id)
    zurueck.sort(key=lambda a: a.tatsaechliches_rueckgabedatum, reverse=True)
    storniert.sort(key=lambda a: a.id)
    return zurueck + storniert


def historie(ausleihen, nutzer_id):
    """Beide Bereiche für einen Nutzer."""
    eigene = eigene_ausleihen(ausleihen, nutzer_id)
    return {
        "aktuelle": aktuelle_ausleihen(eigene),
        "vergangene": vergangene_ausleihen(eigene),
    }


def hinweis_wenn_leer(bereich, ausleihen):
    """Hinweistext für einen leeren Bereich, sonst None.
    bereich ist "aktuelle" oder "vergangene"."""
    if ausleihen:
        return None
    if bereich == "aktuelle":
        return HINWEIS_KEINE_AKTUELLEN
    return HINWEIS_KEINE_VERGANGENEN


def fuer_anzeige(ausleihe):
    """Die Angaben, die zu einer Ausleihe angezeigt werden."""
    angaben = {
        "bezeichnung": ausleihe.gegenstand_name,
        "ausleihdatum": ausleihe.ausleihdatum,
        "enddatum": ausleihe.faelligkeitsdatum,
        "status": ausleihe.ausleihstatus,
    }
    # Das Rückgabedatum gibt es nur, wenn der Gegenstand zurückgegeben wurde
    # (eine stornierte Ausleihe hat keins).
    if ausleihe.tatsaechliches_rueckgabedatum is not None:
        angaben["rueckgabedatum"] = ausleihe.tatsaechliches_rueckgabedatum

    # Zustand nur, wenn er hinterlegt ist (AK 6)
    vorher = getattr(ausleihe, "zustand_vorher", None)
    nachher = getattr(ausleihe, "zustand_nachher", None)
    if vorher is not None:
        angaben["zustand_vorher"] = vorher
    if nachher is not None:
        angaben["zustand_nachher"] = nachher
    return angaben
