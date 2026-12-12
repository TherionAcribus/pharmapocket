# PharmaPocket — frontend

App **Next.js** (App Router, React 19) du projet PharmaPocket — voir le
[README racine](../README.md) pour l'ensemble du démarrage.

## Dev

```bash
npm install
cp .env.example .env.local   # ajuster si besoin
npm run dev                  # http://localhost:3000
```

Variables d'environnement : voir `.env.example`.

## Qualité

```bash
npm run lint        # eslint
npx tsc --noEmit    # types
npm test            # tests unitaires (node:test)
npm run build       # build de production
```

Tout est exécuté en CI (`.github/workflows/ci.yml`).

## Structure

- `src/app/` — routes App Router (pages publiques, `/admin` protégé par son layout)
- `src/components/` — composants partagés (`ui/` = primitives Radix/shadcn)
- `src/lib/api/` — transport et modules par domaine, seule couche qui connaît les URLs
- `src/lib/queries/` — hooks TanStack Query par domaine (cache, invalidations)
- `src/lib/types.ts` — types générés depuis `../openapi/schema.yaml` (`npm run types:generate`),
  ne pas modifier à la main
