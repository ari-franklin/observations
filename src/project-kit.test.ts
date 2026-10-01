import AdmZip from 'adm-zip'
import { existsSync, readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { runInNewContext } from 'node:vm'
import { describe, expect, it } from 'vitest'

type MeetingMetadata = { title: string; sourceDate: Date }
type ImporterContext = { parseMeetingMetadata_?: (name: string, fallbackDate: Date) => MeetingMetadata }

describe('Observations-Lite Project Kit', () => {
  it('contains project setup and each uploadable skill', () => {
    const path = resolve(process.cwd(), 'public/downloads/observations-lite-project-kit.zip')
    expect(existsSync(path)).toBe(true)

    const entries = new AdmZip(path).getEntries().map((entry) => entry.entryName)
    expect(entries).toContain('observations-lite-project-kit/project/PROJECT-SETUP.md')

    const expectedSkills = [
      'setup-observations-lite',
      'run-lite-review',
      'run-weekly-pulse',
      'review-observations-proposals',
      'troubleshoot-observations-access',
    ]

    for (const skill of expectedSkills) {
      expect(entries).toContain(`observations-lite-project-kit/skills/${skill}.zip`)
      expect(entries).toContain(`observations-lite-project-kit/skills/${skill}/SKILL.md`)
    }
    expect(entries).toContain('observations-lite-project-kit/apps-script/gemini-meeting-importer/Code.gs')
    expect(entries).toContain('observations-lite-project-kit/apps-script/gemini-meeting-importer/appsscript.json')
    expect(entries).toContain('observations-lite-project-kit/apps-script/gemini-meeting-importer/README.md')
    expect(entries).not.toContain('observations-lite-project-kit/skills/index-meeting-notes.zip')
    expect(entries.some((entry) => entry.includes('/skills/index-meeting-notes/'))).toBe(false)
    expect(entries.some((entry) => entry.includes('gemini-to-notion-source'))).toBe(false)

    const importer = readFileSync(resolve(process.cwd(), 'apps-script/gemini-meeting-importer/Code.gs'), 'utf8')
    for (const required of [
      'gemini_import_enabled',
      'gemini:',
      'LockService.getScriptLock()',
      'everyMinutes(10)',
      'MAX_FAILURES_=5',
      'notes_seen_ms',
      "'Title','Type','Team','Source date','Source','Captured date','Source / speaker','What changed','Source tab','Discovered date','Card ID','Status'",
      "'Source tab','Gemini Notes'",
      "'Status','accepted'",
    ]) expect(importer).toContain(required)
    for (const forbidden of ['Notion', 'notion.com', 'UrlFetchApp', 'DocumentApp']) expect(importer).not.toContain(forbidden)
  })

  it('derives a meeting timestamp from a Gemini filename and falls back to Drive creation time', () => {
    const importer = readFileSync(resolve(process.cwd(), 'apps-script/gemini-meeting-importer/Code.gs'), 'utf8')
    const context: ImporterContext = {}
    runInNewContext(importer, context)

    const parse = context.parseMeetingMetadata_
    expect(parse).toBeTypeOf('function')
    if (!parse) throw new Error('Importer metadata parser was not defined')

    const filenameDate = parse('Weekly sync - 2026_08_20 15_00 CDT - Notes by Gemini', new Date('2026-08-21T00:00:00Z'))
    expect(filenameDate.title).toBe('Weekly sync')
    expect(filenameDate.sourceDate.toISOString()).toBe('2026-08-20T20:00:00.000Z')

    const fallback = new Date('2026-08-21T00:00:00.000Z')
    const fallbackDate = parse('Weekly sync - Notes by Gemini', fallback)
    expect(fallbackDate.title).toBe('Weekly sync')
    expect(fallbackDate.sourceDate).toBe(fallback)
  })
})
