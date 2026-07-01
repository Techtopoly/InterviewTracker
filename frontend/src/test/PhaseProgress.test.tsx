import { describe, it, expect } from 'vitest'
import { render, screen } from '@testing-library/react'
import PhaseProgress from '../components/PhaseProgress'

describe('PhaseProgress', () => {
  it('shows a dash when total is unknown', () => {
    render(<PhaseProgress current={2} total={null} />)
    expect(screen.getByText('2/—')).toBeInTheDocument()
  })

  it('shows current/total when total is known', () => {
    render(<PhaseProgress current={2} total={4} />)
    expect(screen.getByText('2/4')).toBeInTheDocument()
  })
})
