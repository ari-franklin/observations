export const templateCopyUrl = 'https://docs.google.com/spreadsheets/d/1BbtCLeOweYTmBeexVtHxWb3k-1CQeFvuqbVuc9D4eJA/copy'
export const projectKitUrl = `${import.meta.env.BASE_URL}downloads/observations-lite-project-kit.zip`

export const installSteps = [
  ['Download the Project Kit', 'Download one package with everything you need for ChatGPT.'],
  ['Add the skills to ChatGPT', 'Open ChatGPT’s Skills area and upload the included files.'],
  ['Connect Google Drive', 'Choose the Google account that can open your meeting notes and update your copied Sheet.'],
  ['Make your workspace', 'Copy the Sheet template, create an Observations-Lite ChatGPT project, and add the included setup file.'],
  ['Run a check-in when you want', 'Try a Quick Check-in now, or choose an optional weekday and weekly schedule later.'],
] as const

export const skillGuide = [
  ['@setup-observations-lite', 'Helps you choose which meeting notes to use, how far back to look, and what ChatGPT may save for you.', 'Once when you install; again if you want to change how it works.', 'Makes sure the system follows your choices from the start.'],
  ['@index-meeting-notes', 'Adds a simple list of meetings and links for a time period. It does not read the meeting details or try to draw conclusions.', 'Whenever you want a meeting list, usually weekly or before a planning conversation.', 'Gives you one easy place to find the meetings you may want to revisit.'],
  ['@run-lite-review', 'Looks at a small set of meeting notes, then saves useful quotes, meeting links, and files in your Sheet. It asks before saving a takeaway.', 'On weekdays, or two to three times a week if you prefer a lighter rhythm.', 'Helps you keep up with what happened without having to reread every meeting.'],
  ['@run-weekly-pulse', 'Looks across the week’s meeting notes and brings back the most important themes, plus anything that does not fit the pattern.', 'Once a week, ideally near the end of the week.', 'Helps you step back and see what your week is telling you.'],
  ['@review-observations-proposals', 'Shows you the takeaways and possible decisions that are waiting for your approval.', 'Whenever you are ready to talk through ideas or clear the list.', 'You stay in charge of what becomes a takeaway or decision.'],
  ['@troubleshoot-observations-access', 'Helps when ChatGPT cannot open a meeting note or update your Sheet.', 'Only when something is not working.', 'Explains the smallest next step to get you moving again.'],
] as const
