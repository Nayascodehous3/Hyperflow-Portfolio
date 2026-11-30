# Frontend

**Owner:** Leah Brown (shared UI shell and navigation)

Build the React and Chakra UI interface here. Keep feature screens and components under `src/features/` and reusable layout components under `src/components/`.

## Work areas

- Dashboard, navigation, and code editor layout
- Shared design components and frontend-to-backend integration
- Model metrics and experiment charts: `src/features/metrics/` (Mikayla Brown)

## Run the frontend locally

Use Node.js 22.12 or later in the 22.x line. If you use NVM, select your installed
Node 22 version before running npm. From the repository root, run:

```sh
nvm use 22
cd frontend
npm ci
npm run dev
```

Run the commands in order. `npm ci` installs the versions in `package-lock.json`.
Open [http://localhost:5173](http://localhost:5173) in your browser, or use the
address Vite prints if it picks a different port. Keep the terminal open while
you work. Press **Ctrl+C** in that terminal to stop the server.

To check TypeScript and create a production build, run `npm run build` from
`frontend/`. Vite writes the built files to `dist/`.

The six pages contain placeholder descriptions and run locally without backend
services or API keys.
