import { render, screen } from '@testing-library/react'
import { describe, it, expect } from 'vitest'
import App from './App'
import { AuthProvider } from './contexts/AuthContext'

// Wrapper component that provides auth context
function renderWithAuth(ui: React.ReactElement) {
  return render(
    <AuthProvider>
      {ui}
    </AuthProvider>
  )
}

describe('App', () => {
  it('renders the main heading', () => {
    renderWithAuth(<App />)
    expect(screen.getByText('PDF Audiobook Platform')).toBeInTheDocument()
  })

  it('renders the description', () => {
    renderWithAuth(<App />)
    expect(screen.getByText(/Transform your documents into high-quality audiobooks/i)).toBeInTheDocument()
  })
})
