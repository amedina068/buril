import { fireEvent, screen, waitFor } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import { LogPage } from './pages/LogPage'
import { PlaygroundPage } from './pages/PlaygroundPage'
import { answers, renderWithClient } from './testing'

// Target HTML that runs a script when a page parses it as HTML. It has no double quote,
// so it stays the same inside a JSON string.
const HTML = `<img src=x onerror=document.title='xss'><script>document.title='xss'</script>`

/** No element came from the target HTML, and its script did not run. */
function expectOnlyText() {
  expect(document.querySelector('img, script, iframe')).toBeNull()
  expect(document.title).not.toBe('xss')
}

function run(reply: [number, unknown]) {
  answers(reply)
  renderWithClient(<PlaygroundPage />)
  fireEvent.change(screen.getByLabelText('URL'), { target: { value: 'https://example.com/' } })
  fireEvent.click(screen.getByRole('button', { name: 'Run' }))
}

test.each([
  ['a text body and a header', { status: 200, headers: { 'spb-resolved-url': HTML }, body: HTML, binary: false }],
  ['an error message', { status: 500, headers: {}, body: JSON.stringify({ message: HTML }), binary: false }],
  ['a binary note', { status: 200, headers: {}, body: `The target sent 3 bytes (${HTML}).`, binary: true }],
])('the Playground shows %s of the target as text', async (_, result) => {
  run([200, { duration_ms: 5, truncated: false, ...result }])
  await screen.findByRole('region', { name: 'Result' })
  expect(document.body.textContent).toContain(HTML)
  expectOnlyText()
})

test('the Playground shows an API error with target HTML as text', async () => {
  run([400, { message: `only http and https URLs are allowed: ${HTML}`, field: '' }])
  await waitFor(() => expect(screen.getByRole('status').textContent).toContain(HTML))
  expectOnlyText()
})

test('the Log shows the error text and the key label as text', async () => {
  const row = { id: 1, created_at: '2026-12-14T09:30:00Z', key_label: HTML, host: 'example.com',
    status: 500, kind: 'target_error', duration_ms: 5, error: HTML }
  vi.stubGlobal('fetch', vi.fn((url: string) => Promise.resolve(new Response(JSON.stringify(
    url.includes('/log/labels') ? [HTML] : { rows: [row], next_before: null })))))
  renderWithClient(<LogPage />)
  // The key label cell, the error cell and the key filter option.
  await waitFor(() => expect(screen.getAllByText(HTML)).toHaveLength(3))
  expectOnlyText()
})
