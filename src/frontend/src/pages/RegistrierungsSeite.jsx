import { useEffect, useRef, useState } from 'react'
import { Alert, Box, Button, Paper, Stack, TextField, Typography } from '@mui/material'
import HintBox from '../components/ui/HintBox.jsx'
import { apiRequest } from '../utils/inventarApi.js'
import {
  neueRegistrierung,
  passwortHinweis,
  pruefeRegistrierung,
  registrierungsDaten,
  serverFehler,
} from '../utils/registrierungsFelder.js'

const registrierungUrl = '/api/users/registrierung/'

// AK 12: keine technischen Details. Bei unerwarteten Antworten nennt apiRequest()
// den HTTP-Status oder eine Meldung des Servers; die Seite zeigt stattdessen diesen Text.
const allgemeinerFehler = 'Die Registrierung ist zurzeit nicht möglich. Bitte später erneut versuchen.'

// Registrierung für Ausleiher über die öffentliche Seite (#14).
export default function RegistrierungsSeite({ onAbbrechen, onFertig }) {
  const [werte, setWerte] = useState(neueRegistrierung)
  const [geprueft, setGeprueft] = useState(false)
  const [serverfehler, setServerfehler] = useState({})
  const [meldung, setMeldung] = useState('')
  const [sendet, setSendet] = useState(false)
  const [fehlversuche, setFehlversuche] = useState(0)
  const [konto, setKonto] = useState(null)
  const anfrageAktiv = useRef(false)
  const angezeigt = useRef(true)
  const formular = useRef(null)
  const erfolgstitel = useRef(null)

  useEffect(() => {
    angezeigt.current = true
    return () => { angezeigt.current = false }
  }, [])

  // Nach einem abgelehnten Absenden steht der Cursor im ersten Feld mit Fehler.
  useEffect(() => {
    if (fehlversuche) formular.current?.querySelector('[aria-invalid="true"]')?.focus()
  }, [fehlversuche])

  // Nach dem Erfolg bekommt die Überschrift den Fokus, damit auch ein
  // Bildschirmleser die neue Ansicht ansagt.
  useEffect(() => {
    if (konto) erfolgstitel.current?.focus()
  }, [konto])

  function feldAendern(name, wert) {
    setWerte(alt => ({ ...alt, [name]: wert }))
    setServerfehler(alt => {
      const kopie = { ...alt }
      delete kopie[name]
      return kopie
    })
    setMeldung('')
  }

  async function registrieren(event) {
    event.preventDefault()
    if (anfrageAktiv.current) return
    setGeprueft(true)
    setMeldung('')
    setServerfehler({})
    if (Object.keys(pruefeRegistrierung(werte)).length) {
      setFehlversuche(alt => alt + 1)
      return
    }

    anfrageAktiv.current = true
    setSendet(true)
    try {
      const antwort = await apiRequest(registrierungUrl, {
        method: 'POST',
        data: registrierungsDaten(werte),
      })
      if (angezeigt.current) {
        setKonto({ email: antwort?.email || werte.email.trim() })
        // Die Passwörter bleiben nach dem Erfolg nicht im Formular stehen.
        setWerte(neueRegistrierung())
        setGeprueft(false)
      }
    } catch (error) {
      if (!angezeigt.current) return
      if (error.status === 400) {
        // AK 4, 5, 13: Meldungen des Backends direkt am jeweiligen Feld.
        const feldfehler = serverFehler(error.fields)
        setServerfehler(feldfehler)
        if (Object.keys(feldfehler).length) setFehlversuche(alt => alt + 1)
        else setMeldung('Bitte die Eingaben prüfen.')
      } else if (error.name === 'ApiError' && !error.status) {
        // Keine Verbindung: Der Text von apiRequest() ist bereits allgemein verständlich.
        setMeldung(error.message)
      } else {
        setMeldung(allgemeinerFehler)
      }
    } finally {
      anfrageAktiv.current = false
      if (angezeigt.current) setSendet(false)
    }
  }

  if (konto) {
    return (
      <Paper variant="outlined" sx={{ maxWidth: 640, p: 3 }}>
        <Stack spacing={2}>
          <Typography variant="h4" component="h1" tabIndex={-1} ref={erfolgstitel} sx={{ outline: 'none' }}>
            Verifizierung ausstehend
          </Typography>
          <Alert severity="success" role="status">Dein Konto wurde angelegt.</Alert>
          <Typography>
            Bevor du LeihListe nutzen kannst, muss deine E-Mail-Adresse <strong>{konto.email}</strong> bestätigt
            werden.
          </Typography>
          {/* #15: Hinweis auf die E-Mail mit dem Verifizierungslink ergänzen,
              sobald der Versand an die Registrierung angebunden ist. */}
          <Box>
            <Button variant="contained" onClick={onFertig}>Zur Startseite</Button>
          </Box>
        </Stack>
      </Paper>
    )
  }

  const fehler = { ...(geprueft ? pruefeRegistrierung(werte) : {}), ...serverfehler }

  function textProps(name, label, pflicht = true) {
    const hinweis = fehler[name]
    return {
      name, label, required: pflicht, fullWidth: true, disabled: sendet,
      value: werte[name], error: Boolean(hinweis), helperText: hinweis || undefined,
      onChange: event => feldAendern(name, event.target.value),
    }
  }

  return (
    <Box component="form" noValidate onSubmit={registrieren} aria-busy={sendet} ref={formular}
      sx={{ maxWidth: 640 }}>
      <Stack spacing={2}>
        <Typography variant="h4" component="h1">Registrierung</Typography>
        <Typography>Hier legst du ein Konto an, mit dem du Gegenstände ausleihen kannst.</Typography>
        <HintBox
          title="Du möchtest Gegenstände verleihen?"
          message="Konten für Verleiher werden nicht über dieses Formular angelegt. Wende dich dafür an deine Organisation."
        />
        <Typography variant="body2" color="text.secondary">
          Mit * gekennzeichnete Felder sind Pflichtfelder.
        </Typography>
        {meldung && <Alert severity="error">{meldung}</Alert>}
        <TextField {...textProps('vollstaendiger_name', 'Name (Vor- und Nachname)')}
          autoComplete="name" slotProps={{ htmlInput: { maxLength: 255 } }} />
        <TextField {...textProps('email', 'E-Mail-Adresse')}
          type="email" autoComplete="email" slotProps={{ htmlInput: { maxLength: 254 } }} />
        <TextField {...textProps('passwort', 'Passwort')}
          type="password" autoComplete="new-password" helperText={fehler.passwort || passwortHinweis} />
        <TextField {...textProps('passwort_bestaetigung', 'Passwortbestätigung')}
          type="password" autoComplete="new-password" />
        <TextField {...textProps('telefonnummer', 'Telefonnummer (optional)', false)}
          type="tel" autoComplete="tel" slotProps={{ htmlInput: { maxLength: 50 } }} />
        <Stack direction="row" spacing={1} sx={{ flexWrap: 'wrap', rowGap: 1 }}>
          <Button variant="contained" type="submit" disabled={sendet}>Registrieren</Button>
          <Button type="button" variant="outlined" disabled={sendet} onClick={onAbbrechen}>Abbrechen</Button>
        </Stack>
      </Stack>
    </Box>
  )
}
