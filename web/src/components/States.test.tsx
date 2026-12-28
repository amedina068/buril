import { fireEvent, render, screen } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import { EmptyState, ListError, ListSkeleton, StatusLine } from './States'

test('the status line has a dot only with a tone, and an error is garnet', () => {
  const { rerender } = render(<StatusLine>Loading the keys…</StatusLine>)
  const line = screen.getByRole('status')
  expect([line.textContent, line.className]).toEqual(['Loading the keys…', expect.stringContaining('text-muted-foreground')])
  expect(line.className).not.toContain('before:')
  rerender(<StatusLine tone="ok">Key ci revoked.</StatusLine>)
  expect(line.className).toContain('before:bg-jade')
  expect(line.className).not.toContain('text-muted-foreground')
  rerender(<StatusLine tone="error">ci: the test failed.</StatusLine>)
  expect([line.textContent, line.className]).toEqual(['ci: the test failed.', expect.stringContaining('text-garnet')])
  expect(line.className).toContain('before:bg-garnet')
})

test('the list error shows the server message, and Try again loads the list again', () => {
  const refetch = vi.fn()
  const { rerender } = render(<ListError what="keys" query={{ error: null, refetch }} />)
  expect(screen.queryByRole('alert')).toBeNull()
  rerender(<ListError what="keys" query={{ error: new Error('The database is busy.'), refetch }} />)
  expect(screen.getByRole('alert').textContent).toBe('Cannot load the keys. The database is busy.')
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
  expect(refetch).toHaveBeenCalledTimes(1)
})

test('the empty state title is not a heading, and each part is optional', () => {
  const { rerender } = render(<EmptyState title="No API keys yet." text="Create a key."><button>Create key</button></EmptyState>)
  expect(screen.queryByRole('heading')).toBeNull()
  expect(screen.getByText('No API keys yet.').tagName).toBe('P')
  expect(screen.getByText('Create a key.')).toBeTruthy()
  rerender(<EmptyState><button>Clear filters</button></EmptyState>)
  expect(document.querySelectorAll('p')).toHaveLength(0)
  expect(screen.getByRole('button', { name: 'Clear filters' })).toBeTruthy()
})

test('the list skeleton has three rows that a screen reader skips', () => {
  const { container } = render(<ListSkeleton />)
  expect(container.firstElementChild?.getAttribute('aria-hidden')).toBe('true')
  expect(container.querySelectorAll('[data-slot="skeleton"]')).toHaveLength(3)
})
