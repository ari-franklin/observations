import AdmZip from 'adm-zip'
import { existsSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

describe('Observations-Lite Project Kit', () => {
  it('contains project setup and each uploadable skill', () => {
    const path = resolve(process.cwd(), 'public/downloads/observations-lite-project-kit.zip')
    expect(existsSync(path)).toBe(true)

    const entries = new AdmZip(path).getEntries().map((entry) => entry.entryName)
    expect(entries).toContain('observations-lite-project-kit/project/PROJECT-SETUP.md')

    const expectedSkills = [
      'setup-observations-lite',
      'index-meeting-notes',
      'run-lite-review',
      'run-weekly-pulse',
      'review-observations-proposals',
      'troubleshoot-observations-access',
    ]

    for (const skill of expectedSkills) {
      expect(entries).toContain(`observations-lite-project-kit/skills/${skill}.zip`)
      expect(entries).toContain(`observations-lite-project-kit/skills/${skill}/SKILL.md`)
    }
  })
})
