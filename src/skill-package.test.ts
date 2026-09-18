import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

const root = resolve(process.cwd(), 'skills')
const skillFiles = [
  'setup-observations-lite/SKILL.md',
  'index-meeting-notes/SKILL.md',
  'run-lite-review/SKILL.md',
  'run-weekly-pulse/SKILL.md',
  'review-observations-proposals/SKILL.md',
  'troubleshoot-observations-access/SKILL.md',
]

describe('Observations-Lite skill package', () => {
  it('ships six named skills with Settings-first evidence boundaries', () => {
    expect(skillFiles).toHaveLength(6)
    for (const file of skillFiles) expect(readFileSync(resolve(root, file), 'utf8')).toContain('name:')

    const lite = readFileSync(resolve(root, 'run-lite-review/SKILL.md'), 'utf8')
    expect(lite).toContain('Read Settings, Cards, and Review before reading any source.')
    expect(lite).toContain('Never write an interpretation to Cards as accepted evidence.')
    expect(lite).toContain('Proposals to review now')
  })
})
