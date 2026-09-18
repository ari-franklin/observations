export const templateCopyUrl = 'https://docs.google.com/spreadsheets/d/1BbtCLeOweYTmBeexVtHxWb3k-1CQeFvuqbVuc9D4eJA/copy'
export const projectKitUrl = `${import.meta.env.BASE_URL}downloads/observations-lite-project-kit.zip`

export const installSteps = [
  ['Download the Project Kit', 'Download one tangible package containing the Observations-Lite skills and Work-project setup file.'],
  ['Install the skills', 'In ChatGPT, upload the included skill ZIPs from Plugins → Skills.'],
  ['Connect Google Drive', 'Connect the Google account that can open and update your intended Docs and copied Sheet.'],
  ['Create your workspace', 'Copy the Sheet template, create an Observations-Lite Work project, and add the included project setup file.'],
  ['Run or schedule a review', 'Run Lite Review now, or choose an optional weekday Lite Review and weekly Pulse after setup.'],
] as const
