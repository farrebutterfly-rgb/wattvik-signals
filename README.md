# Wattvik signals (KRETS)

Bevakning av komponentbrist för elektronikinköp. Systemet läser varje dag tillverkarnas
PCN- och EOL-notiser, distributörers marknadsbrev och branschpress, taggar dem och
matchar dem mot en kunds artikellista (BOM). Inköparen får en lista över vilka
artiklar som berörs, med länk till källan. Ingen poäng och inga gissningar: osäkra fält
lämnas tomma.

Byggt för Wattvik (wattvik.com) 2026. Projektet är vilande sedan oktober 2026.

- Python 3.12, PostgreSQL, uv, pytest, ruff, GitHub Actions med Postgres som tjänst i CI
- 107 tester (99 körs utan nätverk, 8 kräver levande källor och hoppas över i CI)
- Endast publika källor. Licensvillkor per källa ligger i `licenses/`

## Vad som finns

- **S1b — publika signalflöden** (`src/krets/ingest.py`)
  Daglig hämtning av publika källor: tillverkar-PCN, distributörsmarknadsbrev,
  branschpress. Endast rubrik+länk+datum lagras. Idempotet via PK
  `(sig_date, source, url)`.
- **S1a — RFQ-ingest** (`src/krets/rfq_ingest.py`)
  CLI som läser `KRETS_RFQ-logg_mall.csv`, validerar svensk header och skriver
  till `rfq`. Duplikatskydd på `rfq_id`.
- **S4-facit — episodbibliotek** (`src/krets/episodes.py`)
  Seedar 15 dokumenterade bristepisoder från `data/episodes_seed.json`.
  Osäkra fält är `NULL` — inga gissningar.

## Snabbstart (en kommandorad per steg)

Se [ONBOARDING.md](ONBOARDING.md) för en icke-teknisk introduktion.

1. Kopiera miljöfilen:
   ```bash
   cp .env.example .env
   ```
2. Starta Postgres (Docker):
   ```bash
   docker run -d --name krets-db --restart unless-stopped \
     -e POSTGRES_USER=krets -e POSTGRES_PASSWORD=krets-local-dev -e POSTGRES_DB=krets \
     -p 127.0.0.1:5434:5432 -v "$PWD/data/pgdata:/var/lib/postgresql/data" postgres:16
   ```
3. Initiera databasen:
   ```bash
   uv run python -m krets init-db
   ```
4. Kör daglig ingest:
   ```bash
   uv run python -m krets ingest
   ```
5. Hämta PCN/EOL via e-post (IMAP kräver `KRETS_IMAP_*`, annars `--from-dir`):
   ```bash
   uv run python -m krets email-ingest --from-dir data/mail_inbox
   ```
6. Importera RFQ-mallen:
   ```bash
   uv run python -m krets rfq-import KRETS_RFQ-logg_mall.csv
   ```
7. Importera universe:
   ```bash
   uv run python -m krets universe-import KRETS_universe_mall.csv
   ```
8. Se driftstatus:
   ```bash
   uv run python -m krets status
   ```
9. Generera veckodigest:
   ```bash
   uv run python -m krets digest
   ```
10. Taggna om signaler:
    ```bash
    uv run python -m krets retag
    ```
11. Korsreferera MPN mot universe/signal/episode:
    ```bash
    uv run python -m krets match min_bom.csv
    ```
12. Synka public_signal till Lovable Cloud:
    ```bash
    uv run python -m krets sync-lovable
    ```
13. Seeda episoder:
    ```bash
    uv run python -m krets seed-episodes
    ```
14. Skriv ut senaste 30 dagarnas PCN/EOL, ett blad per tillverkare och kategori
    (inklusive i dag, minst en dag; endast public_signal från tillverkarkällorna i källregistret, kända licenskällor bortfiltrerade, ingen poäng):
    ```bash
    uv run python -m krets pcn-report --days 30 --out-dir reports
    ```

## Daglig drift

Cron/scheduler kör `ops/run_daily.sh` 06:10 varje dag. På denna maskin styrs
det av Hermes cronjob (se `ops/install_cron.sh` — macOS-systemets `crontab`
kräver extra rättigheter och används därför inte). Körloggar sparas under
`logs/`.

## Tester

```bash
uv run pytest tests/ -v
```

## Källstatus (2026-08-21)

Aktiva: Vishay PCN, J2 Sourcing, Fusion Greensheet, Astute, ECIA, TrendForce.
Parkerade dokumenterade: ST, Infineon, onsemi, NXP, TI, Renesas, Nexperia, IBS,
GlobX (se `licenses/`).

## Dashboard


- Next.js 14-app under `dashboard/`, read-only.
- Läser samma Postgres-vyer (`v_dashboard_*`) som Python-ingesten skriver till.
- Sidor: Översikt, Signaler, Episoder, RFQ, Källstatus.
- Mörkt tema, inga trackers, inga hemligheter i kod.

Starta dashboarden:

```bash
cd dashboard
cp .env.example .env.local
npm install
npm run dev
```

Källstatus för dashboarden finns i `data/sources.json`.

## Regler

- Inga anrop mot Nexar, Digi-Key, Mouser, Farnell eller TME.
- Ingen skrapning av distributörers produktsidor.
- Inga hemligheter i kod; allt som kan variera ligger i `.env`.
- Larmmejl är stubbat till `logs/alerts.log`.
