import AdmZip from 'adm-zip'
import { cpSync, existsSync, mkdirSync, readdirSync, rmSync } from 'node:fs'
import { join, resolve } from 'node:path'
import process from 'node:process'

const root = process.cwd()
const skillsDir = resolve(root, 'skills')
const importerDir = resolve(root, 'apps-script', 'gemini-meeting-importer')
const outputDir = resolve(root, 'public/downloads')
const stagingDir = resolve(root, '.project-kit')
const packageName = 'observations-lite-project-kit.zip'

rmSync(stagingDir, { recursive: true, force: true })
mkdirSync(join(stagingDir, 'skills'), { recursive: true })
cpSync(resolve(root, 'project'), join(stagingDir, 'project'), { recursive: true })
cpSync(resolve(root, 'skills', 'README.md'), join(stagingDir, 'skills', 'README.md'))
cpSync(importerDir, join(stagingDir, 'apps-script', 'gemini-meeting-importer'), { recursive: true })

for (const entry of readdirSync(skillsDir, { withFileTypes: true })) {
  if (!entry.isDirectory()) continue
  if (entry.name === 'index-meeting-notes') continue

  const skillName = entry.name
  cpSync(join(skillsDir, skillName), join(stagingDir, 'skills', skillName), { recursive: true })

  const skillZip = new AdmZip()
  skillZip.addLocalFolder(join(skillsDir, skillName), skillName)
  skillZip.writeZip(join(stagingDir, 'skills', `${skillName}.zip`))
}

mkdirSync(outputDir, { recursive: true })
const kit = new AdmZip()
kit.addLocalFolder(stagingDir, 'observations-lite-project-kit')
kit.writeZip(join(outputDir, packageName))
rmSync(stagingDir, { recursive: true, force: true })

if (!existsSync(join(outputDir, packageName))) throw new Error('Project Kit ZIP was not created')
