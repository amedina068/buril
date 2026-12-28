import { readFileSync } from 'node:fs'
import { screen } from '@testing-library/react'
import { expect, test } from 'vitest'
import { App } from './App'
import { PRODUCT_NAME } from './brand'
import { answers, renderWithClient } from './testing'

test('the footer shows the version of pyproject.toml next to the product name', async () => {
  const version = /^version = "(.+)"$/m.exec(readFileSync('../pyproject.toml', 'utf8'))?.[1]
  expect(__APP_VERSION__).toBe(version)
  history.replaceState(null, '', '/keys')
  answers([200, { needs_setup: false }], [204])
  renderWithClient(<App />)
  expect(await screen.findByText(`${PRODUCT_NAME} ${__APP_VERSION__}`)).toBeTruthy()
})
