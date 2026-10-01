import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import App from './App'

afterEach(cleanup)

describe('Observations-Lite installer', () => {
  it('presents a tangible Project Kit download and template copy action', () => {
    render(<App />)

    expect(screen.getByRole('heading', { name: 'Turn your meeting notes into your own knowledge and context system.' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Download Observations-Lite Project Kit' })).toHaveAttribute('download')
    expect(screen.getByRole('link', { name: /Make a copy of the Sheet template/ })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Copy setup prompt' })).not.toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Before you start' })).toBeInTheDocument()
  })

  it('explains each installed skill with its cadence and purpose', () => {
    render(<App />)

    expect(screen.getByRole('heading', { name: '@setup-observations-lite' })).toBeInTheDocument()
    expect(screen.getByText(/Each item below is a ChatGPT skill/)).toBeInTheDocument()
    expect(screen.getAllByText('Recommended cadence')).toHaveLength(5)
    expect(screen.getAllByText('Why it matters')).toHaveLength(5)
  })
})
