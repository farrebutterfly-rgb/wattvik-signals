# KRETS VPS-migration

Migrera KRETS-pipelinen från utvecklingsmaskin till Ubuntu VPS.

## Förutsättningar

- Ubuntu 22.04+ på målmaskin
- SSH-åtkomst med nyckel
- `.env` fil redo (kopieras manuellt — aldrig i git)

## Snabbstart

```bash
# 1. Torrkörning (lokalt)
./ops/migrate_to_vps.sh --dry-run user@vps.example.com

# 2. Verklig körning
./ops/migrate_to_vps.sh user@vps.example.com
```

## Vad skriptet gör

| Steg | Åtgärd | Idempotent |
|------|--------|------------|
| 1 | Installera git, curl, Docker, uv | Ja |
| 2 | Rsynca kodbas (eller git clone) | Ja |
| 3 | Skapa Python-venv + installera beroenden | Ja |
| 4 | Påminn om manuell `.env`-kopiering | — |
| 5 | Starta Postgres i Docker, initiera schema | Ja |
| 6 | Installera cron-jobb (ingest + backup) | Ja |
| 7 | Kör status + pytest för verifiering | Ja |

## Efter migration

1. Kopiera `.env` till VPS:en (aldrig via git).
2. Vid behov: kör `krets seed-episodes --allow-prod` för att synka episodbiblioteket.
3. Vid behov: kör `krets clean-fixtures --allow-prod` för att rensa testdata.
4. Verifiera sync till Lovable: `krets sync-lovable`.

## Återställning

Senaste backup finns i `~/krets/backups/YYYY-MM-DD/`. Återställ med:

```bash
psql postgresql://krets:PASSWORD@127.0.0.1:5434/krets < backups/YYYY-MM-DD/krets_db.sql
```

## Beroenden på VPS

- Docker + docker compose
- uv (Python-pakethanterare)
- cron
- git
