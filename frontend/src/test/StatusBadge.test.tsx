import { describe, it, expect } from 'vitest'
import { render, screen } from '@testing-library/react'
import StatusBadge from '../components/StatusBadge'

describe('StatusBadge', () => {
  it('renders the status text', () => {
    render(<StatusBadge status="offer" />)
    expect(screen.getByText('offer')).toBeInTheDocument()
  })

  it('falls back to a default style for unknown status', () => {
    render(<StatusBadge status="mystery" />)
    const el = screen.getByText('mystery')
    expect(el.className).toContain('bg-gray-200')
  })
})
