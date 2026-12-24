import { CSPProvider } from '@base-ui/react/csp-provider'
import { QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { queryClient } from './api'
import { App } from './App'
import './styles.css'
import { applyTheme, readTheme } from './theme'

// Set the theme before the first render, so that the page does not flash in the other theme.
applyTheme(readTheme())
const root = document.getElementById('root')
if (!root) throw new Error('index.html has no element with the id root.')
// The CSP blocks <style> elements, so Base UI must not render them.
createRoot(root).render(
  <StrictMode>
    <CSPProvider disableStyleElements>
      <QueryClientProvider client={queryClient}>
        <App />
      </QueryClientProvider>
    </CSPProvider>
  </StrictMode>,
)
