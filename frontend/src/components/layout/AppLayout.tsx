import React from 'react'
import { Navbar } from './Navbar'
import { Footer } from './Footer'
import { SignatureCanvas } from './SignatureCanvas'

interface Props {
  children: React.ReactNode
}

export function AppLayout({ children }: Props) {
  return (
    <div className="min-h-screen bg-ink flex flex-col relative text-text antialiased selection:bg-accent/25 selection:text-white">
      <a href="#main-content" className="skip-link">
        Skip to main content
      </a>

      {/* Signature Topographic & Particle Background */}
      <SignatureCanvas />

      {/* Persistent Top Navigation Bar */}
      <Navbar />

      {/* Main Content Area */}
      <main id="main-content" className="flex-1 flex flex-col relative z-10">
        {children}
      </main>

      {/* Persistent Footer */}
      <Footer />
    </div>
  )
}

