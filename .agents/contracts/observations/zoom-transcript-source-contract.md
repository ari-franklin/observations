# Local Zoom transcript source contract

Load this contract for every Daily Observations run before enumerating the user's configured `zoom_local_root`.

## Authority and root

- The only permitted root is the exact Settings value `zoom_local_root` (`Settings!B13`). When blank or disabled in `Settings!E:G`, skip local Zoom cleanly.
- Access is read-only. Never create, edit, move, rename, delete, quarantine, or normalize a file under this root.
- Do not read audio, video, chat exports, hidden files, `.DS_Store`, symlinks, or any file outside the configured root.
- Do not use a Zoom API, browser session, or plugin. Direct Zoom access is unavailable while the workspace administrator disables the Zoom plugin.
- Never broaden discovery when the root is absent, unreadable, or ambiguous. Continue with other enabled sources and return `partial` with a `source-gap`.

## Activation preflight

Use this source only when the source configuration row in `Settings!E:G` is enabled with a configured root:

```text
Local Zoom transcripts | <zoom_local_root> | TRUE
```

Before every run:

1. Confirm the configured value is the exact absolute root above.
2. Confirm the root exists, is a readable directory, and resolves without following a symlink to a different root.
3. Enumerate only regular `.txt` files directly inside one level of meeting directories. Do not recurse below the transcript-file level.
4. Record inaccessible or malformed items by relative path without exposing transcript text in the run receipt.

## Eligible meeting directories and files

An eligible meeting directory basename begins with:

```text
YYYY-MM-DD HH.MM.SS <meeting name>
```

Interpret that prefix as the meeting start in `America/Chicago`. A directory without the complete prefix is ineligible and is reported; do not infer its date from file metadata.

An eligible transcript file:

- is a regular, non-symlink file directly inside an eligible meeting directory;
- has a case-insensitive `.txt` extension;
- is non-empty and readable as UTF-8 text;
- has a modification time at least ten minutes before the run started; and
- belongs to the requested calendar window, or was modified after `last_zoom_successful_scan_at` and no more than 48 hours before the run.

On the first enabled run, when the checkpoint is blank, scan only the requested calendar window unless the user explicitly requests a backfill. A file that is too new is deferred, not treated as an error.

## Transcript parsing

Recognize an utterance only from this explicit shape:

```text
[Speaker name] HH:MM:SS
One or more following text lines until the next speaker header
```

- Preserve the displayed speaker exactly in `Source / speaker`.
- Join consecutive non-empty utterance lines with a single space while preserving their wording and order.
- Treat the utterance timestamp as local meeting time context, not as a separate source date.
- Use the meeting-directory timestamp as `Source date` and the file modification date as `Discovered date`.
- Text before the first valid speaker header or a malformed segment is un-attributed source text. It may support a factual summary but never a person-attributed quote.
- Never infer an attendee, speaker, meeting title, or missing timestamp.

## Multiple files and duplicate handling

Group eligible files by meeting directory. Count valid parsed utterances in each file. The file with the most valid utterances is the primary transcript; break a tie by lexicographically smallest absolute path.

Create an utterance fingerprint from the meeting-directory relative path, case-folded speaker, displayed timestamp, and whitespace-normalized utterance text. Use the primary file's copy of a duplicate fingerprint and union only non-duplicate utterances from other files.

Then apply the normal accepted-Card duplicate rules across Zoom, Gemini, and Jira evidence:

- The same statement in a Zoom transcript and Gemini note from the same meeting is correlated, not independent corroboration.
- Do not create both a quote Card and a paraphrased Card for the same utterance.
- A later file rename or export name does not make materially identical evidence novel.
- Report duplicate or low-signal utterances only in the withheld count; never create a suppression row.

## Source reference and Card fields

For an accepted Zoom-derived Card:

- `Source` is plain text in this exact form: `Zoom transcript — <meeting directory> | <absolute file path> | sha256:<lowercase file digest>`.
- `Source tab` is `Local Zoom transcript`.
- `Source / speaker` is the explicit bracketed speaker for a quote; otherwise use `Zoom transcript`.
- `Exact evidence` follows the standard quote or `Factual summary:` rule.
- Do not claim that the local path is a Drive link or a remotely accessible URL.

The absolute path plus SHA-256 is the stable source reference for this local adapter. If the file digest changes on a later run, treat it as a revised source and re-run duplicate comparison; do not overwrite an accepted Card silently.

## Checkpoint and failure behavior

`last_zoom_successful_scan_at` is a source-enumeration checkpoint, not evidence. Advance it to the run completion time only after every eligible file was readable, every automatic Card write was verified, and every interpretive proposal was accepted or rejected. Leave it unchanged when the run is interrupted, awaiting approval, or cannot enumerate the root completely.

- No eligible transcripts: continue normally and report zero Zoom transcripts reviewed.
- Root unavailable: continue with accessible sources, return `partial`, and emit `source-gap`.
- File unreadable or invalid UTF-8: skip that file, return `partial`, name the relative path and reason, and leave the checkpoint unchanged.
- File still changing: defer it to the next run without reading it and leave the checkpoint able to include it later.
- Direct Zoom plugin becomes available: do not activate it through this contract. A separate approved contract amendment is required.
