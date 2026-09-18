# Technical reference

## Data model

- `Cards` stores traceable evidence and approved observations.
- `Review` stores interpretation awaiting explicit approval.
- `Settings` is the only user-editable configuration surface for sources and behavior.
- `Canvas` remains the visual workspace for users who prefer a Google Sheets canvas view.

## Static installer

The installer is a Vite + React application. It contains no authentication, server-side code, stored credentials, or API integration. It only links users to a clean Sheet copy and gives them copyable prompts for their ChatGPT session.

`vite.config.ts` sets `base` to `/observations-light/`; retain that value while this project deploys as a GitLab Pages project site.

## Safe extension boundary

Any future Apps Script or scheduled integration must preserve the same evidence boundary: raw traceable evidence may be captured automatically; interpretations remain review-gated. It must not require a user API key in the standard installer path.

## Release checks

Before publishing, run:

```sh
npm run test
npm run typecheck
npm run lint
npm run build
```

Then confirm the rendered page contains no instructions to install Codex, configure an API key, or provide Drive credentials.
