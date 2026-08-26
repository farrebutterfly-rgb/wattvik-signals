# KRETS — Onboarding för icke-teknisk medgrundare

**Vad KRETS gör**

KRETS är vår egen signalbevakning för elektronikkomponenter. Den läser offentliga källor (tillverkar-PCN-listor, branschpress, RSS-flöden) och inkommande mejl från tillverkare. Allt sparas i en lokal databas. Syftet är att tidigt se EOL/PCN, prishöjningar och brister så vi kan varna kunder och göra bättre inköp.

**Automatisk spegling till sajten**

Varje morgon kl 06:10 synkas alla nya `public_signal`-rader automatiskt till Lovable Cloud (`krets-nolma.lovable.app`). Du behöver inte göra något manuellt — det sker som sista steg i det dagliga cron-jobbet. Vid 0 nya rader skickas ingenting.

Systemet är uppdelat i tre lager:

1. **Insamling** (`email-ingest`, `ingest`) — hämtar signaler.
2. **Anrikning** (`retag`, `match`, `digest`) — taggar signaler och korsrefererar mot vårt sortiment.
3. **Riskfakta** — vi visar *att* något har hänt, inte *hur riskabelt* det är. Riskmodellen (S3) byggs separat efter 2026-10-13.

---

## Vanliga kommandon

Alla kommandon körs från terminalen i mappen `~/krets`.

### 1. Se systemets hälsa

```bash
uv run python -m krets status
```

Visar senaste körning, antal signaler, arkivstorlek och per källa: senaste datum, dagar sedan senaste signal, antal senaste 7 dagen.

### 2. Kör allt manuellt en gång

```bash
ops/run_daily.sh
```

Kör i ordning:
1. Hämta PCN/EOL-mejl (om IMAP är konfigurerat).
2. Hämta webbkällor.
3. Taggning + larmstubb.
4. Generera veckodigest.
5. Synka `public_signal` till Lovable Cloud (om URL/nyckel är satt).

Cron kör samma skript varje morgon kl 06:10. Backup körs kl 06:30.

### 3. Lägg till en RFQ

```bash
uv run python -m krets rfq-add
```

Programmet frågar fält för fält på svenska. Obligatoriska fält markeras med `*`. Tryck `q` och Enter när som helst för att avbryta utan att spara. Godkänn med `j` i slutet. Raden sparas både i databasen och i `data/rfq_log.csv`.

### 4. Importera en RFQ-logg från CSV

```bash
uv run python -m krets rfq-import KRETS_RFQ-logg_mall.csv
```

Mallen visar exakt formatet. Felaktiga rader skrivs ut med radnummer.

### 5. Importera sortimentet (universe)

```bash
uv run python -m krets universe-import KRETS_universe_mall.csv
```

Varje rad är en MPN vi övervakar. Dubbletter skippas.

### 6. Kolla en BOM mot signalflödet

```bash
uv run python -m krets match min_bom.csv
```

CSV-filen behöver minst en kolumn som heter `mpn`. Output är fakta: "MPN X har en PCN-signal 2026-08-20 från ST". Ingen riskscore.

### 7. Generera BOM-rapport för kund

```bash
uv run python -m krets bom-report min_bom.csv --out-dir reports/
```

Skapar `reports/bom-report-YYYY-MM-DD.html` + `.md`. Fristående HTML med design: cream-bakgrund, Instrument Serif-rubriker, mono för data. Per MPN: signaler (90 dagar) + historiska episoder. Rader utan träff listas under "Inga signaler". Sidfot: "PILOTRAPPORT — KRETS". Ingen riskscore, inga rekommendationer — endast dokumenterade observationer.

### 8. Titta på senaste veckosammanfattningen

```bash
uv run python -m krets digest --days 7
```

Skriver ut markdown och sparar i `digests/2026-08-22.md`.

### 9. Synka till Lovable Cloud

```bash
uv run python -m krets sync-lovable
```

Pushar endast `public_signal` (det kunder får se). Utan `KRETS_LOVABLE_INGEST_URL` och `KRETS_INGEST_KEY` gör den ingenting. Körs automatiskt varje morgon kl 06:10 via cron; du behöver normalt inte köra den manuellt.

### 9. Kolla loggar

| Logg | Innehåll |
|------|----------|
| `logs/cron.log` | Start/stop för dagliga körningar |
| `logs/ingest-YYYYMMDD.log` | Detaljer från senaste körning |
| `logs/krets-YYYYMMDD.log` | Allmänna händelser |
| `logs/alerts.log` | Larmträffar (PCN/EOL/price_hike mot universe) |
| `logs/email_errors.log` | Mejl som inte kunde tolkas |
| `backups/` | Dagliga DB-dumpar + arkiv |
| `digests/` | Veckosammanfattningar |
| `reports/` | BOM-rapporter (HTML + markdown) |

---

## Viktiga regler

Dessa gäller tillsvidare:

- **Aldrig UPDATE** — vi ändrar aldrig befintliga rader. Bara INSERT.
- **Endast offentliga källor** enligt arbetsordern. Inga anrop mot Nexar, Digi-Key, Mouser, Farnell eller TME.
- **Ingen skrapning** av distributörers produktsidor.
- **Inga nya källor** utan godkännande.
- **Ingen riskscore eller sannolikhet** i kod/output före 2026-10-13.
- **Ingen kunddata lämnar maskinen** — vi synkar aldrig `rfq`, `episode`, `universe` eller mejl utåt.
- **Hemligheter i `.env`**, aldrig i kod eller logg.

---

## Veckorutin

Varje måndag morgon:

1. Kör `uv run python -m krets status` — kontrollera att alla källor har signaler.
2. Läs senaste `digests/YYYY-MM-DD.md`.
3. Kolla `logs/alerts.log` — finns nya PCN/EOL- eller price_hike-träffar mot universe?
4. Om något ser konstigt ut: öppna `logs/ingest-YYYYMMDD.log`.
5. Lämna RFQ-rader via `uv run python -m krets rfq-add` löpande under veckan.

---

## Om något går snett

- **Databasen strular?** Återställ senaste backup: `uv run python ops/backup_restore_test.py`.
- **Källan har slutat fungera?** Står i `logs/ingest-YYYYMMDD.log`. Kontakta inte agenten mitt i natten — det är en featurefråga, inte driftstopp.
- **Vill du lägga till en ny källa?** Skriv en kort order; agenten får inte hitta på egna källor.

---

## Nästa steg som väntar på dig

1. ~~Sätt `KRETS_LOVABLE_INGEST_URL` och `KRETS_INGEST_KEY` i Lovable och i driftmaskinens `.env`.~~ **KLART 2026-08-22.**
2. ~~Säkerställ att Lovable-endpointen `/api/ingest` är deployad och svarar med JSON.~~ **KLART 2026-08-22.**
3. Skapa GitHub-org + repo och ge agenten remote-URL + token så `release` kan pushas.
4. Registrera `signals@<domän>` på de sju PCN-tillverkarutskicken när vi är redo att aktivera dem.
