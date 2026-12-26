// Felder und Regeln des Registrierungsformulars (#14).
//
// Das Formular prüft dieselben Regeln mit denselben Texten wie das Backend
// (users/domaene/regeln.py), damit Nina alle Fehler sofort am Feld sieht.
// Entscheidend bleibt die Prüfung im Backend; die Antwort 400 wird ebenfalls
// am Feld angezeigt.

const pflichtfelder = ['vollstaendiger_name', 'email', 'passwort', 'passwort_bestaetigung']
const felder = [...pflichtfelder, 'telefonnummer']

// Gleiche Werte wie PASSWORT_MIN_LAENGE und SONDERZEICHEN in users/domaene/regeln.py.
// Wer sie ändert, ändert beide Stellen.
export const passwortMinLaenge = 10
export const sonderzeichen = '!@#$%^&*()-_=+?.,;:'

export const passwortHinweis = `Mindestens ${passwortMinLaenge} Zeichen, mit Großbuchstabe, `
  + `Kleinbuchstabe, Ziffer und Sonderzeichen (${sonderzeichen}).`

const meldungPflichtfeld = 'Dieses Feld ist ein Pflichtfeld.'
const meldungEmailUngueltig = 'Bitte eine gültige E-Mail-Adresse eingeben.'
const meldungPasswoerterVerschieden = 'Die Passwörter stimmen nicht überein.'

export function neueRegistrierung() {
  return {
    vollstaendiger_name: '',
    email: '',
    passwort: '',
    passwort_bestaetigung: '',
    telefonnummer: '',
  }
}

// Gibt zurück, was dem Passwort fehlt (leere Liste = alle Regeln erfüllt).
// Entspricht passwort_maengel() im Backend: Die Länge zählt Zeichen, nicht
// UTF-16-Einheiten; Groß- und Kleinbuchstaben gelten für alle Schriften.
export function passwortMaengel(passwort) {
  const zeichen = Array.from(passwort)
  const maengel = []
  if (zeichen.length < passwortMinLaenge) maengel.push(`mindestens ${passwortMinLaenge} Zeichen`)
  if (!/\p{Uppercase}/u.test(passwort)) maengel.push('einen Großbuchstaben')
  if (!/\p{Lowercase}/u.test(passwort)) maengel.push('einen Kleinbuchstaben')
  if (!/[0-9]/.test(passwort)) maengel.push('eine Ziffer')
  if (!zeichen.some(einzelnes => sonderzeichen.includes(einzelnes))) {
    maengel.push(`ein Sonderzeichen (${sonderzeichen})`)
  }
  return maengel
}

// Nur das Offensichtliche: ein @ mit Text davor und danach, keine Leerzeichen.
// Ob die Adresse wirklich gültig ist, entscheidet das Backend.
function emailSiehtGueltigAus(email) {
  const at = email.lastIndexOf('@')
  return at > 0 && at < email.length - 1 && !/\s/.test(email)
}

// Prüft alle Felder auf einmal und gibt {feld: meldung} zurück (leer = keine Fehler).
export function pruefeRegistrierung(werte) {
  const fehler = {}
  for (const feld of pflichtfelder) {
    if (!werte[feld].trim()) fehler[feld] = meldungPflichtfeld
  }

  if (!fehler.email && !emailSiehtGueltigAus(werte.email.trim())) {
    fehler.email = meldungEmailUngueltig
  }

  if (!fehler.passwort) {
    const maengel = passwortMaengel(werte.passwort)
    if (maengel.length) fehler.passwort = `Das Passwort braucht ${maengel.join(', ')}.`
  }

  if (!fehler.passwort && !fehler.passwort_bestaetigung
      && werte.passwort !== werte.passwort_bestaetigung) {
    fehler.passwort_bestaetigung = meldungPasswoerterVerschieden
  }
  return fehler
}

// Daten für POST /api/users/registrierung/. Passwörter bleiben unverändert:
// Leerzeichen gehören zum Passwort.
export function registrierungsDaten(werte) {
  const daten = {
    vollstaendiger_name: werte.vollstaendiger_name.trim(),
    email: werte.email.trim(),
    passwort: werte.passwort,
    passwort_bestaetigung: werte.passwort_bestaetigung,
  }
  const telefonnummer = werte.telefonnummer.trim()
  if (telefonnummer) daten.telefonnummer = telefonnummer
  return daten
}

// Antwort 400 des Backends ({feld: [meldung, …]}) als {feld: meldung} für das Formular.
// Einträge, die zu keinem Feld gehören, bleiben unberücksichtigt.
export function serverFehler(antwort) {
  const fehler = {}
  for (const feld of felder) {
    const meldungen = [antwort?.[feld]].flat().filter(text => typeof text === 'string' && text)
    if (meldungen.length) fehler[feld] = meldungen.join(' ')
  }
  return fehler
}
