# Trishul UI Redesign — Frontend Only

This update refreshes the dashboard presentation while preserving the existing simulation engine and application behavior.

## Updated files
- `src/App.tsx` — application shell, header, workspace overview, navigation and page hierarchy.
- `src/components/Panels/Sidebar.tsx` — configuration sidebar presentation; existing selection state, callbacks, rule values and baseline metrics remain connected.
- `src/index.css` — responsive layout, terminal styling, cards, tabs, spacing and component presentation.
- `index.html` — page title and theme metadata.
- `public/favicon.svg` — Trishul browser icon (retained).

## Intentionally untouched
- `src/data/firms.ts`
- `src/types/index.ts`
- `src/utils/simulation.ts`
- `src/utils/tradeParser.ts`
- `src/hooks/*`
- `src/api/bridges.ts`
- Existing chart and simulation panel implementation files.

## Run locally
```powershell
npm install
npm run dev
```

For a production compile:
```powershell
npm run build
```
