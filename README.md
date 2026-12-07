# Hustle-city
Its a lifestyle simulator tycoon.

---

## Kantenwerk Wachstumsbot (`bot/`)

Ein KI-Berater (Claude) im Browser, der dir hilft, **Kantenwerk** aufzubauen und zu expandieren.

**Was der Bot kann**
- **Lernt dein Business kennen** und speichert ein Firmenprofil (Angebot, Zielkunden, Preise, Ziele, Engpässe …)
- **Recherchiert im Web**: Wettbewerber, Marktpreise, Förderprogramme, Trends – mit Quellen
- **Erstellt Strategien**: Wachstumspläne, Marketing, Vertrieb, Preisgestaltung, Expansion
- **Führt eine Roadmap**: konkrete Aufgaben mit Priorität und Termin, abhakbar in der Seitenleiste
- **Speichert Notizen**: wichtige Ergebnisse gehen nicht verloren
- Merkt sich das Gespräch auch nach einem Neustart

### Starten

1. Zugang zur Claude-API einrichten (einmalig):
   ```bash
   ant auth login          # Browser-Anmeldung mit deinem Claude-Console-Konto
   # oder: export ANTHROPIC_API_KEY=sk-ant-...   (Schlüssel aus console.anthropic.com)
   ```
2. Bot starten:
   ```bash
   cd bot
   ./start.sh
   ```
3. Im Browser **http://localhost:8000** öffnen.

Ohne Skript: `pip install -r requirements.txt` und dann `uvicorn app:app --port 8000` im Ordner `bot/`.

### Einstellungen (optional, Umgebungsvariablen)

| Variable | Standard | Bedeutung |
|---|---|---|
| `KANTENWERK_MODEL` | `claude-opus-5-5` | Claude-Modell |
| `KANTENWERK_EFFORT` | `high` | Denktiefe: `low`, `medium`, `high`, `xhigh`, `max` (höher = gründlicher, teurer) |
| `PORT` | `8000` | Port für `start.sh` |

### Daten

Profil, Roadmap, Notizen und Chatverlauf liegen als JSON in `bot/data/` (nicht im Git). „Neues Gespräch“ leert nur den Chat – Profil, Roadmap und Notizen bleiben.

### Aufbau

| Datei | Inhalt |
|---|---|
| `bot/app.py` | Webserver (FastAPI) mit Streaming-Chat-Endpunkt |
| `bot/agent.py` | Claude-Anbindung: Tools, Websuche, Gesprächsschleife |
| `bot/prompts.py` | Persönlichkeit und Arbeitsweise des Beraters – hier anpassen |
| `bot/storage.py` | Ablage für Profil, Aufgaben, Notizen, Verlauf |
| `bot/static/` | Weboberfläche |
