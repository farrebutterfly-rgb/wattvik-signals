# KRETS Dashboard

Next.js 14-read-only-dashboard för KRETS. Läser samma Postgres-vyer som ingesten skriver till.

## Setup

```bash
cd dashboard
cp .env.example .env.local
npm install
npm run dev
```

Öppna http://localhost:3000.

## Krav

- Postgres för KRETS måste vara igång (se repo-root `README.md`).
- Dashboarden läser endast från vyer i Postgres; den skriver aldrig.

## Deploy

Bygg och deploya till Vercel / VPS. Sätt `DATABASE_URL` som env-variabel.
