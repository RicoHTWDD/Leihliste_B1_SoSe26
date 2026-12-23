"""
Service: Ausleihhistorie lesen (#41)

Ablauf wie im Sequenzdiagramm docs/…/ziel_dynamische_Sicht_41.puml:
1. Ausleihen des Nutzers aus der Datenbank lesen (Infrastruktur)
2. in einfache Werte umwandeln – die Domäne bekommt keine Datenbank-Objekte
3. Domäne (domaene/historie.py, #210) einordnen, sortieren und Anzeige/Hinweise bestimmen lassen
"""
from dataclasses import dataclass
from datetime import date
from typing import Optional

from lending.domaene import historie
from lending.infrastruktur.models import Ausleihe


@dataclass(frozen=True)
class AusleiheWerte:
    """Eine Ausleihe als reine Werte – genau die Felder, die historie.py erwartet."""
    id: int
    nutzer_id: int
    gegenstand_name: str
    ausleihdatum: date
    faelligkeitsdatum: date
    tatsaechliches_rueckgabedatum: Optional[date]
    ausleihstatus: str
    zustand_vorher: Optional[str]
    zustand_nachher: Optional[str]


def _als_werte(ausleihe):
    return AusleiheWerte(
        id=ausleihe.id,
        nutzer_id=ausleihe.nutzer_id,
        gegenstand_name=ausleihe.gegenstandsexemplar.gegenstand.name,
        ausleihdatum=ausleihe.ausleihdatum,
        faelligkeitsdatum=ausleihe.faelligkeitsdatum,
        tatsaechliches_rueckgabedatum=ausleihe.tatsaechliches_rueckgabedatum,
        ausleihstatus=ausleihe.ausleihstatus,
        zustand_vorher=ausleihe.zustand_vorher,
        zustand_nachher=ausleihe.zustand_nachher,
    )


def historie_lesen(nutzer):
    """Aktuelle und vergangene Ausleihen des Nutzers, sortiert, mit Hinweisen bei leeren Bereichen."""
    # 1. nur Ausleihen dieses Nutzers laden (AK 1), Gegenstand gleich mitladen
    ausleihen = (Ausleihe.objects
                 .select_related('gegenstandsexemplar__gegenstand')
                 .filter(nutzer=nutzer))

    # 2. in einfache Werte umwandeln
    werte = [_als_werte(a) for a in ausleihen]

    # 3. Domäne: einordnen + sortieren (AK 2, 3, 7, 8), Angaben (AK 4–6), Hinweise (AK 9, 10)
    bereiche = historie.historie(werte, nutzer.id)
    aktuelle = bereiche["aktuelle"]
    vergangene = bereiche["vergangene"]
    return {
        "aktuelle": [historie.fuer_anzeige(a) for a in aktuelle],
        "vergangene": [historie.fuer_anzeige(a) for a in vergangene],
        "hinweis_aktuelle": historie.hinweis_wenn_leer("aktuelle", aktuelle),
        "hinweis_vergangene": historie.hinweis_wenn_leer("vergangene", vergangene),
    }