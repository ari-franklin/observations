export const templateCopyUrl = 'https://docs.google.com/spreadsheets/d/1BbtCLeOweYTmBeexVtHxWb3k-1CQeFvuqbVuc9D4eJA/copy'
export const projectKitUrl = `${import.meta.env.BASE_URL}downloads/observations-lite-project-kit.zip`

export const installSteps = [
  ['Download the Project Kit', 'Download one package with everything you need for ChatGPT.'],
  ['Add the skills to ChatGPT', 'Open ChatGPT’s Skills area and upload the included files.'],
  ['Connect Google Drive', 'Choose the Google account that can open your meeting notes and update your copied Sheet.'],
  ['Make your workspace', 'Copy the Sheet template, create an Observations-Lite ChatGPT project, and add the included setup file. If you choose Gemini Notes, you can also install the optional one-time importer.'],
  ['Run a check-in when you want', 'Try a Quick Check-in now, or choose an optional weekday and weekly schedule later.'],
] as const

export const skillGuide = [
  ['@setup-observations-lite', 'Sets up your Sheet and optional Gemini note importer.', 'Once when you install.', 'Keeps your source choices in one place.'],
  ['@run-lite-review', 'Reviews linked meeting sources and saves traceable evidence.', 'On weekdays or a lighter rhythm.', 'Keeps useful details ready to revisit.'],
  ['@run-weekly-pulse', 'Finds supported weekly patterns and proposals.', 'Once a week.', 'Helps you step back.'],
  ['@review-observations-proposals', 'Lets you approve, reject, or edit proposed interpretations.', 'When ready.', 'You remain the decision maker.'],
  ['@troubleshoot-observations-access', 'Explains a blocked source or Sheet update.', 'Only when needed.', 'Finds the smallest safe next step.'],
] as const
