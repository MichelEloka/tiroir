import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { App } from './App'
import { Secours } from './Secours'
import './polices.css'
import './style.css'
import { suivreTheme } from './theme'

suivreTheme()
createRoot(document.getElementById('racine')!).render(
  <StrictMode>
    <Secours><App /></Secours>
  </StrictMode>,
)
