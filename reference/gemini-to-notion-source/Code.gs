/**
 * Gemini/Meet recordings -> Notion MNM database with a native AI Meeting Notes block.
 *
 * Flow, per new recording found in Drive:
 *   1. create a page in the MNM database from its default ("Meeting") template
 *   2. stream the recording from Drive into a Notion file upload (multi-part for >20MB)
 *   3. create a native meeting_notes block on the page, so Notion AI generates
 *      its own Summary / Notes / Transcript tabs
 *
 * Work is resumable: each run has a time budget, state lives in Script Properties,
 * and a job continues on the next trigger where it left off. Nothing is processed twice.
 *
 * Setup: see README.md, then run installTriggers() once.
 */
 
var NOTION_VERSION = '2026-03-11';
var NOTION_API = 'https://api.notion.com/v1';
 
// MNM database data source (Product AF workspace).
var DEFAULT_DATA_SOURCE_ID = '1f4a06d2-543e-81fc-928c-000b2dae2d71';
 
var PART_SIZE = 10 * 1024 * 1024;        // Notion allows 5-20MB per part
var SINGLE_PART_MAX = 20 * 1024 * 1024;  // above this, multi-part is required
var MAX_RUNTIME_MS = 4.5 * 60 * 1000;    // leave headroom under the 6 min quota
var UPLOAD_TTL_MS = 50 * 60 * 1000;      // a file upload expires ~1h after creation
 
var RECORDING_MIMES = ['video/mp4', 'video/quicktime', 'video/webm', 'audio/mp4', 'audio/mpeg', 'audio/wav'];
 
var MEETING_LABEL = '🗣️ meeting';
var TEMPLATE_NAME = 'Meeting';
 
// Meet names artifacts "<meeting> - <date> <tz> - Recording" and
// "<meeting> - <date> <tz> - Notes by Gemini".
var RECORDING_SUFFIX = 'Recording';
var NOTES_SUFFIX = 'Notes by Gemini';
var NOTES_MIME = 'application/vnd.google-apps.document';
 
/** Entry point. Wired to a time-driven trigger by installTriggers(). */
function run() {
  var lock = LockService.getScriptLock();
  if (!lock.tryLock(10 * 1000)) {
    log('another run is in progress, skipping');
    return;
  }
  var deadline = Date.now() + MAX_RUNTIME_MS;
  try {
    resumeJobs(deadline);
    discoverNotesDocs(deadline);
  } finally {
    lock.releaseLock();
  }
}
 
/* ------------------------------------------------------------------ config */
 
function props() {
  return PropertiesService.getScriptProperties();
}
 
function config(key, fallback) {
  var value = props().getProperty(key);
  if (value === null || value === '') {
    if (fallback === undefined) {
      throw new Error('missing required script property: ' + key);
    }
    return fallback;
  }
  return value;
}
 
function notionToken() {
  return config('NOTION_TOKEN');
}
 
function dataSourceId() {
  return config('NOTION_DATA_SOURCE_ID', DEFAULT_DATA_SOURCE_ID);
}
 
// Target the "Meeting" template by id so it works regardless of which
// template the database currently defaults to.
function pageTemplate() {
  var id = templateId();
  if (!id) return { type: 'default', timezone: timezone() };
  return { type: 'template_id', template_id: id, timezone: timezone() };
}
 
function templateId() {
  var cached = props().getProperty('TEMPLATE_ID');
  if (cached) return cached;
 
  var found = '';
  try {
    var list = notion('get', '/data_sources/' + dataSourceId() + '/templates', null);
    var templates = list.templates || [];
    for (var i = 0; i < templates.length; i++) {
      if (String(templates[i].name).trim() === TEMPLATE_NAME) {
        found = templates[i].id;
        break;
      }
    }
  } catch (err) {
    log('template lookup failed: ' + err);
    return '';
  }
 
  if (!found) {
    log('no template named "' + TEMPLATE_NAME + '"; using database default');
    return '';
  }
 
  props().setProperty('TEMPLATE_ID', found);
  return found;
}
 
function timezone() {
  return config('TIMEZONE', Session.getScriptTimeZone() || 'America/Chicago');
}
 
/* ----------------------------------------------------------------- discover */
 
/**
 * Every recording visible to you, newest first — your own Meet Recordings folder
 * plus anything shared with you by another organizer.
 */
function findRecordings() {
  var iterator = DriveApp.searchFiles(
    'title contains "' + RECORDING_SUFFIX + '" and trashed = false');
  var files = [];
  while (iterator.hasNext()) {
    var file = iterator.next();
    if (RECORDING_MIMES.indexOf(file.getMimeType()) === -1) continue;
    if (file.getName().indexOf(RECORDING_SUFFIX) === -1) continue;
    files.push(file);
  }
  files.sort(function (a, b) { return b.getDateCreated() - a.getDateCreated(); });
  return files;
}
 
/**
 * Every Gemini notes doc visible to you, newest first — Google Docs only (a
 * non-Doc copy of the same notes can't be exported as text), one per meeting.
 */
function findGeminiNotesDocs() {
  var iterator = DriveApp.searchFiles(
    'title contains "' + NOTES_SUFFIX + '" and trashed = false');
  var docs = [];
  while (iterator.hasNext()) {
    var doc = iterator.next();
    if (doc.getName().indexOf(NOTES_SUFFIX) === -1) continue;
    if (doc.getMimeType() !== NOTES_MIME) continue;
    docs.push(doc);
  }
  docs.sort(function (a, b) { return b.getDateCreated() - a.getDateCreated(); });
 
  var seen = {};
  var unique = [];
  for (var i = 0; i < docs.length; i++) {
    var key = meetingKey(docs[i].getName());
    if (seen[key]) continue;
    seen[key] = true;
    unique.push(docs[i]);
  }
  return unique;
}
 
/**
 * The main path: every Gemini notes doc created since the last cursor becomes an
 * MNM page carrying that doc's full text. Gemini's own notes and transcript are
 * high enough fidelity, so no recording is uploaded — use processFileById() when
 * you specifically want Notion AI to generate its own from the video.
 */
function discoverNotesDocs(deadline) {
  var cursor = Number(props().getProperty('NOTES_SEEN_MS') ||
    props().getProperty('SKIP_SEEN_MS') || 0);
  if (!cursor) {
    // First run: only look back a day so an old archive isn't bulk-imported.
    cursor = Date.now() - 24 * 60 * 60 * 1000;
  }
 
  var docs = findGeminiNotesDocs();
  var candidates = [];
  for (var d = 0; d < docs.length; d++) {
    var created = docs[d].getDateCreated().getTime();
    if (created <= cursor) continue;
    if (props().getProperty('notes:' + docs[d].getId())) continue;
    if (props().getProperty('skipped:' + docs[d].getId())) continue;  // handled by an older version
    candidates.push({ doc: docs[d], created: created });
  }
  candidates.sort(function (a, b) { return a.created - b.created; });
 
  var newest = cursor;
  for (var i = 0; i < candidates.length; i++) {
    if (Date.now() > deadline) break;
    var doc = candidates[i].doc;
    try {
      log('notes page: ' + createNotesPage(doc));
      props().setProperty('notes:' + doc.getId(), '1');
      newest = Math.max(newest, candidates[i].created);
    } catch (err) {
      // Leave the cursor behind this doc so the next run retries it.
      log('notes page failed for ' + doc.getName() + ': ' + err);
      break;
    }
  }
  props().setProperty('NOTES_SEEN_MS', String(newest));
}
 
/**
 * Creates the MNM page for one meeting and writes Gemini's notes (every tab of
 * the doc) into the Notes tab of the template's meeting-notes block — the
 * Transcript tab isn't writable through the API. Links the Drive recording when
 * one is visible, otherwise the notes doc. Returns the page URL.
 */
function createNotesPage(notesDoc) {
  var recording = recordingForMeeting(notesDoc.getName());
  var job = {
    name: notesDoc.getName(),
    url: recording ? recording.getUrl() : notesDoc.getUrl(),
    createdMs: notesDoc.getDateCreated().getTime()
  };
  // Read the notes first so a doc we can't read doesn't leave an empty page behind.
  var text = docPlainText(notesDoc.getId());
  var page = notion('post', '/pages', {
    parent: { type: 'data_source_id', data_source_id: dataSourceId() },
    properties: {
      Title: { title: [{ type: 'text', text: { content: meetingTitle(job) } }] },
      Date: { date: { start: meetingStart(job) } },
      URL: { url: job.url },
      label: { multi_select: [{ name: MEETING_LABEL }] }
    },
    template: pageTemplate()
  });
 
  var target = notesTabBlockId(page.id) || page.id;
  appendParagraphs(target, text);
  return page.url;
}
 
/** Writes a Gemini doc's notes into a page that came out empty. */
function fillNotesForPage(pageId, docId) {
  var text = docPlainText(docId);
  var target = notesTabBlockId(pageId) || pageId;
  appendParagraphs(target, text);
  log('wrote ' + text.length + ' chars into ' + pageId);
}
 
/** The Notes tab of the first meeting_notes block on a page, if there is one. */
function notesTabBlockId(pageId) {
  var children = notion('get', '/blocks/' + pageId + '/children?page_size=100', null);
  var results = children.results || [];
  for (var i = 0; i < results.length; i++) {
    if (results[i].type !== 'meeting_notes') continue;
    var kids = results[i].meeting_notes && results[i].meeting_notes.children;
    if (kids && kids.notes_block_id) return kids.notes_block_id;
  }
  return '';
}
 
/**
 * A Google Doc as plain text, including every tab. Gemini writes multi-tab docs
 * (Summary / Transcript / …) and Drive's text export only returns one tab, so
 * the Docs API is the primary path and the export is the fallback.
 */
function docPlainText(docId) {
  var text = '';
  try {
    text = docTabsText(docId);
  } catch (err) {
    log('docs api read failed (' + err + '), falling back to drive export');
  }
  if (!text.replace(/\s/g, '')) text = driveExportText(docId);
  if (!text.replace(/\s/g, '')) throw new Error('doc has no readable text: ' + docId);
  return text;
}
 
/** Concatenates the text of every tab of a doc via the Docs API. */
function docTabsText(docId) {
  var url = 'https://docs.googleapis.com/v1/documents/' + encodeURIComponent(docId) +
    '?includeTabsContent=true';
  var response = UrlFetchApp.fetch(url, {
    headers: { Authorization: 'Bearer ' + ScriptApp.getOAuthToken() },
    muteHttpExceptions: true
  });
  if (response.getResponseCode() >= 300) {
    throw new Error('docs api ' + response.getResponseCode());
  }
  var doc = JSON.parse(response.getContentText());
  var parts = [];
  if (doc.tabs && doc.tabs.length) {
    collectTabs(doc.tabs, parts);
  } else if (doc.body) {
    parts.push(bodyText(doc.body));
  }
  return parts.join('\n');
}
 
function collectTabs(tabs, parts) {
  for (var i = 0; i < tabs.length; i++) {
    var tab = tabs[i];
    var docTab = tab.documentTab;
    if (docTab) {
      var title = tab.tabProperties && tab.tabProperties.title;
      if (title) parts.push('## ' + title);
      parts.push(bodyText(docTab.body));
    }
    if (tab.childTabs && tab.childTabs.length) collectTabs(tab.childTabs, parts);
  }
}
 
function bodyText(body) {
  var content = (body && body.content) || [];
  var out = [];
  for (var i = 0; i < content.length; i++) {
    var paragraph = content[i].paragraph;
    if (!paragraph) continue;
    var elements = paragraph.elements || [];
    var line = '';
    for (var e = 0; e < elements.length; e++) {
      if (elements[e].textRun) line += elements[e].textRun.content;
    }
    out.push(line.replace(/\n$/, ''));
  }
  return out.join('\n');
}
 
/** Drive's plain-text export (first tab only on multi-tab docs). */
function driveExportText(docId) {
  var url = 'https://www.googleapis.com/drive/v3/files/' + encodeURIComponent(docId) +
    '/export?mimeType=text/plain&supportsAllDrives=true';
  var response = UrlFetchApp.fetch(url, {
    headers: { Authorization: 'Bearer ' + ScriptApp.getOAuthToken() },
    muteHttpExceptions: true
  });
  if (response.getResponseCode() >= 300) {
    throw new Error('doc export failed: ' + response.getResponseCode());
  }
  return response.getContentText();
}
 
/**
 * Writes text as paragraph blocks, honouring Notion's 2000-character rich-text
 * limit and 100-children-per-request limit.
 */
function appendParagraphs(blockId, text) {
  var lines = String(text).replace(/\r/g, '').split('\n');
  var blocks = [];
  for (var i = 0; i < lines.length; i++) {
    var line = lines[i];
    do {
      var slice = line.substring(0, 1900);
      line = line.substring(1900);
      blocks.push({
        object: 'block',
        type: 'paragraph',
        paragraph: { rich_text: slice ? [{ type: 'text', text: { content: slice } }] : [] }
      });
    } while (line.length);
  }
  for (var start = 0; start < blocks.length; start += 90) {
    notion('patch', '/blocks/' + blockId + '/children', {
      children: blocks.slice(start, start + 90)
    });
  }
}
 
/** Normalizes recording/notes filenames to a shared per-meeting key. */
function meetingKey(name) {
  return String(name)
    .replace(/\s*[-–]\s*(Recording|Notes by Gemini).*$/i, '')
    .replace(/\s+[A-Z]{2,4}$/, '')
    .toLowerCase()
    .replace(/\s+/g, ' ')
    .trim();
}
 
/* --------------------------------------------------------------- job state */
 
function jobKey(fileId) { return 'job:' + fileId; }
function doneKey(fileId) { return 'done:' + fileId; }
 
function loadJob(fileId) {
  var raw = props().getProperty(jobKey(fileId));
  return raw ? JSON.parse(raw) : null;
}
 
function saveJob(fileId, job) {
  props().setProperty(jobKey(fileId), JSON.stringify(job));
}
 
function finishJob(fileId, pageId) {
  props().deleteProperty(jobKey(fileId));
  props().setProperty(doneKey(fileId), pageId || 'done');
}
 
function isDone(fileId) {
  return props().getProperty(doneKey(fileId)) !== null;
}
 
function pendingJobIds() {
  var all = props().getKeys();
  var ids = [];
  for (var i = 0; i < all.length; i++) {
    if (all[i].indexOf('job:') === 0) ids.push(all[i].substring(4));
  }
  return ids;
}
 
/* ------------------------------------------------------------ state machine */
 
function resumeJobs(deadline) {
  var ids = pendingJobIds();
  for (var i = 0; i < ids.length; i++) {
    if (Date.now() > deadline) return;
    try {
      advance(ids[i], deadline);
    } catch (err) {
      var job = loadJob(ids[i]) || { fileId: ids[i] };
      job.lastError = String(err);
      job.errorCount = (job.errorCount || 0) + 1;
      saveJob(ids[i], job);
      log('job ' + ids[i] + ' failed: ' + err);
      if (job.errorCount >= 5) {
        abandonJob(ids[i], job);
      }
    }
  }
}
 
/**
 * Stops retrying a recording that keeps failing. The page already exists, so
 * rather than leaving it blank it gets Gemini's own notes if that doc is
 * readable, and either way you get an email saying what happened.
 */
function abandonJob(fileId, job) {
  var pageId = job.pageId || '';
  var filled = '';
  if (pageId) {
    var doc = notesDocForMeeting(job.name);
    if (doc) {
      try {
        fillNotesForPage(pageId, doc.getId());
        filled = doc.getUrl();
      } catch (err) {
        log('notes fallback failed for ' + job.name + ': ' + err);
      }
    }
  }
  finishJob(fileId, pageId);
  log('gave up on ' + fileId + ' after ' + job.errorCount + ' failures');
 
  var body = 'The recording for "' + job.name + '" could not be uploaded to Notion ' +
    'after ' + job.errorCount + ' attempts, so Notion AI could not generate its notes.\n\n' +
    'Last error: ' + job.lastError + '\n' +
    'Drive file: ' + (job.url || fileId) + '\n' +
    'Notion page: ' + (pageId ? 'https://app.notion.com/p/' + pageId.replace(/-/g, '') : 'not created') + '\n' +
    (filled ? 'Gemini\'s own notes were written into that page instead (' + filled + ').\n'
            : 'The page has no notes — add them by hand.\n') +
    '\nTo retry the upload, run processFileById(\'' + fileId + '\') in the Apps Script editor.';
  MailApp.sendEmail({
    to: Session.getEffectiveUser().getEmail(),
    subject: 'Notion meeting notes: upload failed for ' + job.name,
    body: body
  });
}
 
/** The Gemini notes doc for the same meeting as a recording filename, if any. */
function notesDocForMeeting(recordingName) {
  var key = meetingKey(recordingName);
  var docs = findGeminiNotesDocs();
  for (var i = 0; i < docs.length; i++) {
    if (meetingKey(docs[i].getName()) === key) return docs[i];
  }
  return null;
}
 
/** The recording for the same meeting as a notes-doc filename, if one is visible. */
function recordingForMeeting(notesDocName) {
  var key = meetingKey(notesDocName);
  var recordings = findRecordings();
  for (var i = 0; i < recordings.length; i++) {
    if (meetingKey(recordings[i].getName()) === key) return recordings[i];
  }
  return null;
}
 
function advance(fileId, deadline) {
  var job = loadJob(fileId);
  if (!job) return;
 
  if (job.step === 'page') {
    job.pageId = createMeetingPage(job);
    job.step = 'upload';
    saveJob(fileId, job);
  }
 
  if (job.step === 'upload') {
    // Restart the upload if the previous session is close to expiring.
    if (job.uploadId && job.uploadStartedMs && Date.now() - job.uploadStartedMs > UPLOAD_TTL_MS) {
      log('upload session for ' + job.name + ' expired, restarting');
      job.uploadId = null;
      job.nextPart = 1;
    }
    if (!job.uploadId) {
      var created = createFileUpload(job);
      job.uploadId = created.id;
      job.parts = created.parts;
      job.nextPart = 1;
      job.uploadStartedMs = Date.now();
      saveJob(fileId, job);
    }
    while (job.nextPart <= job.parts) {
      if (Date.now() > deadline) {
        saveJob(fileId, job);
        log('upload paused at part ' + job.nextPart + '/' + job.parts + ' for ' + job.name);
        return;
      }
      sendPart(job, job.nextPart);
      job.nextPart += 1;
      saveJob(fileId, job);
    }
    if (job.parts > 1) {
      completeFileUpload(job.uploadId);
    }
    job.step = 'block';
    saveJob(fileId, job);
  }
 
  if (job.step === 'block') {
    createMeetingNotesBlock(job);
    log('done: ' + job.name + ' -> page ' + job.pageId);
    finishJob(fileId, job.pageId);
  }
}
 
/* --------------------------------------------------------------- Notion API */
 
function notion(method, path, body, extraHeaders) {
  var headers = {
    Authorization: 'Bearer ' + notionToken(),
    'Notion-Version': NOTION_VERSION
  };
  if (extraHeaders) {
    for (var k in extraHeaders) headers[k] = extraHeaders[k];
  }
  var options = {
    method: method,
    headers: headers,
    muteHttpExceptions: true
  };
  if (body instanceof Object && !(body.file)) {
    options.contentType = 'application/json';
    options.payload = JSON.stringify(body);
  } else if (body) {
    options.payload = body; // multipart form-data (UrlFetchApp builds it from the Blob)
  }
  return fetchWithRetry(NOTION_API + path, options);
}
 
function fetchWithRetry(url, options) {
  var wait = 2000;
  for (var attempt = 1; attempt <= 5; attempt++) {
    var response = UrlFetchApp.fetch(url, options);
    var code = response.getResponseCode();
    if (code >= 200 && code < 300) {
      var text = response.getContentText();
      return text ? JSON.parse(text) : {};
    }
    if (code === 429 || code >= 500) {
      Utilities.sleep(wait);
      wait *= 2;
      continue;
    }
    throw new Error(url + ' -> HTTP ' + code + ' ' + response.getContentText().slice(0, 500));
  }
  throw new Error(url + ' -> retries exhausted');
}
 
function createMeetingPage(job) {
  var page = notion('post', '/pages', {
    parent: { type: 'data_source_id', data_source_id: dataSourceId() },
    properties: {
      Title: { title: [{ type: 'text', text: { content: meetingTitle(job) } }] },
      Date: { date: { start: meetingStart(job) } },
      URL: { url: job.url },
      label: { multi_select: [{ name: MEETING_LABEL }] }
    },
    template: pageTemplate()
  });
  return page.id;
}
 
function createFileUpload(job) {
  var filename = safeFilename(job.name);
  if (job.size <= SINGLE_PART_MAX) {
    var single = notion('post', '/file_uploads', {
      mode: 'single_part',
      filename: filename,
      content_type: job.mime
    });
    return { id: single.id, parts: 1 };
  }
  var parts = Math.ceil(job.size / PART_SIZE);
  var multi = notion('post', '/file_uploads', {
    mode: 'multi_part',
    number_of_parts: parts,
    filename: filename,
    content_type: job.mime
  });
  return { id: multi.id, parts: parts };
}
 
function sendPart(job, partNumber) {
  var start = (partNumber - 1) * PART_SIZE;
  var end = Math.min(start + PART_SIZE, job.size) - 1;
  var chunk = driveBytes(job.fileId, start, end, job.mime, safeFilename(job.name));
  var payload = { file: chunk };
  if (job.parts > 1) {
    payload.part_number = String(partNumber);
  }
  notion('post', '/file_uploads/' + job.uploadId + '/send', payload);
}
 
function completeFileUpload(uploadId) {
  var result = notion('post', '/file_uploads/' + uploadId + '/complete', {});
  if (result.status !== 'uploaded') {
    throw new Error('upload not finalized, status=' + result.status);
  }
}
 
function createMeetingNotesBlock(job) {
  var block = notion('post', '/blocks/meeting_notes', {
    parent: { type: 'page_id', page_id: job.pageId },
    source: { type: 'file_upload', file_upload_id: job.uploadId }
  });
  removeEmptyMeetingNotes(job.pageId, block.id);
}
 
/**
 * The Meeting template ships an empty meeting_notes block; drop it so the page
 * is left with only the one generated from the recording.
 */
function removeEmptyMeetingNotes(pageId, keepBlockId) {
  try {
    var children = notion('get', '/blocks/' + pageId + '/children?page_size=100', null);
    var results = children.results || [];
    for (var i = 0; i < results.length; i++) {
      if (results[i].type !== 'meeting_notes') continue;
      if (results[i].id === keepBlockId) continue;
      notion('delete', '/blocks/' + results[i].id, null);
    }
  } catch (err) {
    log('could not clean template meeting_notes block: ' + err);
  }
}
 
/**
 * Optional helper: returns 'transcription_in_progress' | 'summary_in_progress' |
 * 'notes_ready' | 'failed' for a meeting_notes block.
 */
function meetingNotesStatus(blockId) {
  var block = notion('get', '/blocks/' + blockId, null);
  return block.meeting_notes && block.meeting_notes.status;
}
 
/* ---------------------------------------------------------------- Drive I/O */
 
/** Streams a byte range straight out of Drive so large files never load whole. */
function driveBytes(fileId, start, end, mime, filename) {
  var url = 'https://www.googleapis.com/drive/v3/files/' + encodeURIComponent(fileId) +
    '?alt=media&supportsAllDrives=true';
  var response = UrlFetchApp.fetch(url, {
    method: 'get',
    headers: {
      Authorization: 'Bearer ' + ScriptApp.getOAuthToken(),
      Range: 'bytes=' + start + '-' + end
    },
    muteHttpExceptions: true
  });
  var code = response.getResponseCode();
  if (code !== 200 && code !== 206) {
    throw new Error('Drive read failed: HTTP ' + code);
  }
  return response.getBlob().setName(filename).setContentType(mime);
}
 
/* ----------------------------------------------------------------- helpers */
 
/**
 * "Weekly sync - 2026/08/20 15:00 CDT - Recording" -> "Weekly sync"
 * (Gemini notes docs use underscores: "... - 2026_08_20 15_00 CDT - Notes by Gemini".)
 */
function meetingTitle(job) {
  var title = String(job.name)
    .replace(/\.[a-z0-9]{2,4}$/i, '')
    .replace(/\s*[-–]\s*(Recording|Notes by Gemini).*$/i, '')
    .replace(/\s*[-–]\s*\d{4}[/_]\d{2}[/_]\d{2}[^-–]*$/, '')
    .replace(/\s*\([^)]*\)\s*$/, '')
    .trim();
  return title || 'Meeting';
}
 
/**
 * Meeting start from the filename ("... - 2026/08/20 15:00 CDT - Recording"),
 * which beats the Drive creation time (that's when processing finished).
 */
function meetingStart(job) {
  var match = /(\d{4})[/_](\d{2})[/_](\d{2})\s+(\d{2})[:_](\d{2})\s*([A-Z]{2,4})?/
    .exec(String(job.name));
  if (!match) return isoDate(job.createdMs);
  var offset = zoneOffset(match[6]);
  if (offset === null) {
    return match[1] + '-' + match[2] + '-' + match[3] + 'T' + match[4] + ':' + match[5] + ':00';
  }
  return match[1] + '-' + match[2] + '-' + match[3] + 'T' + match[4] + ':' + match[5] + ':00' + offset;
}
 
function zoneOffset(abbreviation) {
  var offsets = {
    EDT: '-04:00', EST: '-05:00',
    CDT: '-05:00', CST: '-06:00',
    MDT: '-06:00', MST: '-07:00',
    PDT: '-07:00', PST: '-08:00',
    UTC: '+00:00', GMT: '+00:00'
  };
  var found = offsets[String(abbreviation).toUpperCase()];
  return found === undefined ? null : found;
}
 
function safeFilename(name) {
  return String(name).replace(/[^\w.\- ]+/g, '_').slice(0, 120);
}
 
function isoDate(ms) {
  return Utilities.formatDate(new Date(ms), timezone(), "yyyy-MM-dd'T'HH:mm:ssXXX");
}
 
function log(message) {
  console.log('[gemini-to-notion] ' + message);
}
 
/* -------------------------------------------------------- setup / utilities */
 
/** Run once after setting NOTION_TOKEN. Replaces any existing trigger. */
function installTriggers() {
  var existing = ScriptApp.getProjectTriggers();
  for (var i = 0; i < existing.length; i++) {
    if (existing[i].getHandlerFunction() === 'run') ScriptApp.deleteTrigger(existing[i]);
  }
  ScriptApp.newTrigger('run').timeBased().everyMinutes(10).create();
  log('trigger installed (every 10 minutes)');
}
 
/** Sanity check: token works, database is reachable, recordings folder resolves. */
function checkSetup() {
  var me = notion('get', '/users/me', null);
  log('notion auth ok: ' + (me.name || me.id));
  var ds = notion('get', '/data_sources/' + dataSourceId(), null);
  log('data source ok: ' + JSON.stringify(ds.name || ds.title));
  log('template: ' + TEMPLATE_NAME + ' -> ' + (templateId() || 'not found, using default'));
  log('recordings visible in Drive: ' + findRecordings().length);
  log('gemini notes docs visible in Drive: ' + findGeminiNotesDocs().length);
  log('notifications go to: ' + Session.getEffectiveUser().getEmail());
  log('pending jobs: ' + JSON.stringify(pendingJobIds()));
}
 
/** Logs the 20 newest recordings with their file ids and processing state. */
function listRecentRecordings() {
  var all = findRecordings();
  for (var i = 0; i < Math.min(20, all.length); i++) {
    var id = all[i].getId();
    var state = isDone(id) ? 'processed' : (loadJob(id) ? 'in progress' : 'not processed');
    log(all[i].getDateCreated().toISOString() + '  ' + state + '  ' + id + '  ' + all[i].getName());
  }
  if (!all.length) log('no recordings visible in Drive');
}
 
/** Logs every in-flight recording job: which step, upload progress, last error. */
function jobStatus() {
  var ids = pendingJobIds();
  if (!ids.length) log('no jobs in flight');
  for (var i = 0; i < ids.length; i++) {
    var job = loadJob(ids[i]) || {};
    log(ids[i] + '  step=' + job.step +
      '  size=' + Math.round((job.size || 0) / 1048576) + 'MB' +
      '  part=' + (job.nextPart || '-') + '/' + (job.parts || '-') +
      '  errors=' + (job.errorCount || 0) +
      (job.lastError ? '  last=' + job.lastError : '') +
      '  ' + job.name);
  }
}
 
/**
 * Explains why recent meetings have or haven't produced a page: the cursor, and
 * per Gemini notes doc whether it was already handled and whether a recording
 * is visible for an optional native run.
 */
function diagnose() {
  var notesSeen = Number(props().getProperty('NOTES_SEEN_MS') ||
    props().getProperty('SKIP_SEEN_MS') || 0);
  log('notes cursor NOTES_SEEN_MS: ' +
    (notesSeen ? new Date(notesSeen).toISOString() : 'unset'));
  log('pending jobs: ' + JSON.stringify(pendingJobIds()));
 
  var recordings = findRecordings();
  var byKey = {};
  for (var r = 0; r < recordings.length; r++) {
    byKey[meetingKey(recordings[r].getName())] = recordings[r];
  }
 
  var docs = findGeminiNotesDocs();
  for (var d = 0; d < Math.min(10, docs.length); d++) {
    var doc = docs[d];
    var createdMs = doc.getDateCreated().getTime();
    var recording = byKey[meetingKey(doc.getName())];
    var reasons = [];
    if (recording) {
      reasons.push('recording ' + recording.getId() +
        (isDone(recording.getId()) ? ' (processed)' : ' (not processed)'));
    } else {
      reasons.push('no recording visible');
    }
    if (props().getProperty('notes:' + doc.getId()) ||
        props().getProperty('skipped:' + doc.getId())) {
      reasons.push('already handled');
    }
    if (createdMs <= notesSeen) reasons.push('older than notes cursor');
    log(doc.getDateCreated().toISOString() + '  ' + doc.getName() +
      '  [' + reasons.join('; ') + ']  ' + doc.getId());
  }
  if (!docs.length) log('no gemini notes docs visible in Drive');
}
 
/** Processes the n newest unprocessed recordings (default 1). */
function backfillRecent(n) {
  var limit = n || 1;
  var all = findRecordings().filter(function (f) { return !isDone(f.getId()); });
  for (var i = 0; i < Math.min(limit, all.length); i++) {
    processFileById(all[i].getId());
  }
}
 
/**
 * Creates the page for one Gemini notes doc now, ignoring the cursor and the
 * once-per-meeting guard.
 */
function processNotesDocById(docId) {
  var url = createNotesPage(DriveApp.getFileById(docId));
  props().setProperty('notes:' + docId, '1');
  log('notes page: ' + url);
}
 
/** Process one specific Drive file now, ignoring the discovery cursor. */
function processFileById(fileId) {
  var file = DriveApp.getFileById(fileId);
  saveJob(fileId, {
    step: 'page',
    fileId: fileId,
    name: file.getName(),
    size: file.getSize(),
    mime: file.getMimeType(),
    createdMs: file.getDateCreated().getTime(),
    url: file.getUrl()
  });
  props().deleteProperty(doneKey(fileId));
  advance(fileId, Date.now() + MAX_RUNTIME_MS);
}
