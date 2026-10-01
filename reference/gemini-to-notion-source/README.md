# Gemini-to-Notion source reference

> **Reference only — not shipped in the Observations-Lite Project Kit and not a supported runtime artifact.**

This directory preserves the user-supplied Apps Script that originally imports Google Meet/Gemini material into a Notion meeting-notes database. It is retained solely as implementation research for the Gemini Meeting Importer design.

The planned Observations-Lite importer is a separate, Google Sheets-targeted script to be created in `apps-script/gemini-meeting-importer/`. It must retain only the approved reusable behavior (Drive discovery, filename parsing, lock, cursor, retry, diagnostics, trigger lifecycle, and fifth-failure notification) and must not retain Notion configuration, API calls, uploads, page creation, blocks, or credentials.

`Code.gs` preserves the supplied source content; its only normalization is a final newline added by the repository patch workflow. `appsscript.json` records the manifest supplied with it. Neither file should be copied into an Apps Script project for this product.
