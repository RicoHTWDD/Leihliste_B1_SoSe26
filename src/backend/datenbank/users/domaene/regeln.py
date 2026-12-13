
"""
Domäne: fachliche Regeln der E-Mail-Verifizierung (#15).

Prüft die Zulässigkeit einer Verifizierungsanfrage
und die Gültigkeit eines Verifizierungstokens.
"""


class RegelVerstoss(Exception):
    """Fachlicher Fehler mit Meldungen je Feld."""

    def __init__(self, feldfehler):
        super().__init__(feldfehler)
        self.feldfehler = feldfehler


def pruefe_verifizierungsanfrage(kontostatus):
    if kontostatus != "verifizierung_ausstehend":
        raise RegelVerstoss({
            "kontostatus": "Eine Verifizierung ist nicht möglich."
        })


def pruefe_token_einloesung(
    kontostatus,
    token_typ,
    gueltig_bis,
    verwendet_am,
    invalidiert_am,
    jetzt
):
    if (
        kontostatus != "verifizierung_ausstehend"
        or token_typ != "email_verifizierung"
        or gueltig_bis <= jetzt
        or verwendet_am is not None
        or invalidiert_am is not None
    ):
        raise RegelVerstoss({
            "token": "Der Link ist ungültig oder abgelaufen."
        })
