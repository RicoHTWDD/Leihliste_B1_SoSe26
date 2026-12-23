"""
Domäne: fachliche Regeln für Ausleihanfragen (lending)

Kennt weder Datenbank noch HTTP: bekommt Werte und entscheidet.
Herkunft der Regeln: #134 (Validierung des Zeitraums), #136 (Pflichtfelder),
Statusänderung mit Ablehnungsgrund (genehmigen / ablehnen / update_status).
"""

STATUS_EINGEREICHT = "eingereicht"
STATUS_GENEHMIGT = "genehmigt"
STATUS_ABGELEHNT = "abgelehnt"

# Welche Status gelten als „offen“ (Endpunkt offen/)
OFFENE_STATUS = (STATUS_EINGEREICHT,)

MELDUNG_START_ZUKUNFT = "Das Startdatum muss in der Zukunft liegen."
MELDUNG_ENDE_NACH_START = "Das Rückgabedatum muss nach dem Startdatum liegen."
MELDUNG_START_FEHLT = "Das Startdatum ist erforderlich."
MELDUNG_ENDE_FEHLT = "Das Rückgabedatum ist erforderlich."
MELDUNG_GEGENSTAND_FEHLT = "Ein Gegenstand muss ausgewählt werden."
MELDUNG_GRUND_FEHLT = "Ablehnungsgrund ist erforderlich"
MELDUNG_GRUND_BEI_ABLEHNUNG_FEHLT = "Ablehnungsgrund ist bei Ablehnung erforderlich"


class RegelVerstoss(Exception):
    """Fachlicher Fehler mit einer Meldung (z. B. bei Statusänderungen)."""

    def __init__(self, meldung):
        super().__init__(meldung)
        self.meldung = meldung


def pruefe_pflichtfelder_neue_anfrage(startdatum, enddatum, gegenstand_vorhanden):
    """Nur bei neuen Anfragen: Start, Ende und Gegenstand müssen angegeben sein. → {feld: meldung}"""
    fehler = {}
    if startdatum is None:
        fehler["startdatum"] = MELDUNG_START_FEHLT
    if enddatum is None:
        fehler["enddatum"] = MELDUNG_ENDE_FEHLT
    if not gegenstand_vorhanden:
        fehler["gegenstand"] = MELDUNG_GEGENSTAND_FEHLT
    return fehler


def pruefe_zeitraum(startdatum, enddatum, heute, startdatum_geaendert, enddatum_geaendert):
    """
    Zeitraum einer Anfrage (#134). → {feld: meldung}, leer = in Ordnung
    - Ein neu gesetztes oder geändertes Startdatum muss in der Zukunft liegen (heute zählt nicht).
    - Ändert sich der Zeitraum, muss das Rückgabedatum nach dem Startdatum liegen.
    Unveränderte alte Daten werden nicht erneut geprüft (bestehende Anfragen bleiben bearbeitbar).
    """
    fehler = {}
    if startdatum is not None and startdatum_geaendert and startdatum <= heute:
        fehler["startdatum"] = MELDUNG_START_ZUKUNFT
    if (startdatum is not None and enddatum is not None
            and (startdatum_geaendert or enddatum_geaendert)
            and enddatum <= startdatum):
        fehler["enddatum"] = MELDUNG_ENDE_NACH_START
    return fehler


def pruefe_statuswechsel(neuer_status, ablehnungsgrund, erlaubte_status):
    """update_status: Status muss bekannt sein; bei Ablehnung ist ein Grund Pflicht."""
    if neuer_status not in erlaubte_status:
        raise RegelVerstoss(f"Ungültiger Status. Erlaubt: {list(erlaubte_status)}")
    if neuer_status == STATUS_ABGELEHNT and not ablehnungsgrund:
        raise RegelVerstoss(MELDUNG_GRUND_BEI_ABLEHNUNG_FEHLT)


def pruefe_ablehnung(ablehnungsgrund):
    """ablehnen: ein Ablehnungsgrund ist Pflicht."""
    if not ablehnungsgrund:
        raise RegelVerstoss(MELDUNG_GRUND_FEHLT)