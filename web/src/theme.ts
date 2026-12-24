export type Theme = 'system' | 'light' | 'dark'

const KEY = 'theme'

/** The stored theme. With no storage or no stored value, the CSS follows the system. */
export function readTheme(): Theme {
  try {
    const value = localStorage.getItem(KEY)
    if (value === 'light' || value === 'dark') return value
  } catch { /* The browser blocks the storage. */ }
  return 'system'
}

/** Set data-theme on <html>. The CSS reads it before the system preference. */
export function applyTheme(theme: Theme) {
  if (theme === 'system') document.documentElement.removeAttribute('data-theme')
  else document.documentElement.setAttribute('data-theme', theme)
}

export function saveTheme(theme: Theme) {
  applyTheme(theme)
  try {
    if (theme === 'system') localStorage.removeItem(KEY)
    else localStorage.setItem(KEY, theme)
  } catch { /* The choice then lasts until the page closes. */ }
}
