import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import App from './App'

describe('Observations-Lite installer', () => {
  it('presents a tangible Project Kit download and template copy action', () => {
    render(<App />)

    expect(screen.getByRole('heading', { name: 'Turn your meeting notes into your own knowledge and context system.' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Download Observations-Lite Project Kit' })).toHaveAttribute('download')
    expect(screen.getByRole('link', { name: /Make a copy of the Sheet template/ })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Copy setup prompt' })).not.toBeInTheDocument()
  })
})
