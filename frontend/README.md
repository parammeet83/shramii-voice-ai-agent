# Shramii AI dashboard

Next.js (App Router), TypeScript, Tailwind CSS, shadcn/ui, Lucide icons and Recharts.

```powershell
npm install
npm run dev        # http://localhost:3000
npm run lint
npm run typecheck
npm run build
```

Pages fetch data on the Next.js server from the FastAPI backend. If the backend is not on
`http://127.0.0.1:8000`, copy `.env.example` to `.env.local` and change `API_BASE_URL`.

| Path | Contents |
| --- | --- |
| `src/app` | One folder per page |
| `src/components/layout` | Sidebar and header |
| `src/components/ui` | shadcn/ui components |
| `src/lib` | API client, types, labels and navigation |
