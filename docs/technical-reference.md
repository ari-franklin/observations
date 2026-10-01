# Technical reference

## Data model

- `Cards` stores traceable evidence and approved observations.
- `Review` stores interpretation awaiting explicit approval.
- `Settings` is the only user-editable configuration surface for sources and behavior.
- `Canvas` remains the visual workspace for users who prefer a Google Sheets canvas view.

## Static installer

The installer is a Vite + React application. It contains no authentication, server-side code, stored credentials, or API integration. It only links users to a clean Sheet copy and gives them copyable prompts for their ChatGPT session.

`vite.config.ts` sets `base` to `/observations-light/`; retain that value while this project deploys as a GitLab Pages project site.

## Optional Gemini importer

`apps-script/gemini-meeting-importer/` is a user-installed, Sheets-bound Apps Script. It discovers accessible Docs named with the `Notes by Gemini` suffix and writes metadata-only Activity Cards. It uses a script lock, a durable `gemini:` Card ID, a 24-hour initial cursor, and one approximate ten-minute trigger. It does not read document bodies or call external services.

The standard installer path still requires no API key. Raw traceable evidence may be captured automatically; interpretations remain review-gated.

## Release checks

Before publishing, run:

```sh
npm run test
npm run typecheck
npm run lint
npm run build
```

Then confirm the rendered page contains no instructions to install Codex, configure an API key, or provide Drive credentials.
