import { gzipSync } from 'node:zlib'
import type { Plugin } from 'vite'

// The budgets in KB, gzip level 9. A slow phone on a weak signal loads the entry path first.
const BUDGET = { entry: 110, js: 140, chunk: 25, css: 16, fonts: 80 }
const INLINE = /<style[\s>]|\sstyle\s*=|<script(?![^>]*\ssrc=)[^>]*>/i

export type BuildFile =
  | { type: 'chunk'; fileName: string; code: string; isEntry: boolean; imports: string[] }
  | { type: 'asset'; fileName: string; source: string | Uint8Array }

// 1 KB is 1000 bytes, the same unit as the gzip column of Vite.
const kb = (bytes: number) => bytes / 1000

/** Measure the build files against the budget. Return each problem and one size line. */
export function check(files: BuildFile[]) {
  const size = (file: BuildFile) => gzipSync(file.type === 'chunk' ? file.code : file.source, { level: 9 }).length
  const sum = (list: BuildFile[]) => kb(list.reduce((total, file) => total + size(file), 0))
  const chunks = new Map<string, Extract<BuildFile, { type: 'chunk' }>>()
  for (const file of files) if (file.type === 'chunk') chunks.set(file.fileName, file)
  const entry = new Set<string>()
  const visit = (name: string) => {
    if (entry.has(name)) return
    entry.add(name)
    for (const next of chunks.get(name)?.imports ?? []) visit(next)
  }
  for (const file of chunks.values()) if (file.isEntry) visit(file.fileName)
  const lazy = [...chunks.values()].filter((file) => !entry.has(file.fileName))
  const largest = lazy.map((file) => ({ name: file.fileName, kb: sum([file]) })).sort((a, b) => b.kb - a.kb)
  const items = [
    { name: 'The entry chunk and its static imports', label: 'entry', kb: sum([...entry].flatMap((name) => chunks.get(name) ?? [])), budget: BUDGET.entry },
    { name: 'All JS', label: 'all JS', kb: sum([...chunks.values()]), budget: BUDGET.js },
    ...largest.map((file) => ({ name: `The lazy chunk ${file.name}`, label: '', kb: file.kb, budget: BUDGET.chunk })),
    { name: 'The CSS', label: 'CSS', kb: sum(files.filter((file) => file.fileName.endsWith('.css'))), budget: BUDGET.css },
    { name: 'The fonts', label: 'fonts', kb: sum(files.filter((file) => /\.woff2?$/.test(file.fileName))), budget: BUDGET.fonts },
  ]
  const problems = items.filter((item) => item.kb > item.budget)
    .map((item) => `${item.name} is ${item.kb.toFixed(1)} KB gzip. The budget is ${item.budget} KB.`)
  const html = files.find((file) => file.fileName === 'index.html')
  if (html?.type === 'asset' && INLINE.test(String(html.source))) {
    problems.push('index.html has an inline style or script, which the CSP blocks.')
  }
  const shown = items.filter((item) => item.label).map((item) => `${item.label} ${item.kb.toFixed(1)} KB / ${item.budget}`)
  shown.splice(2, 0, `largest lazy chunk ${(largest[0]?.kb ?? 0).toFixed(1)} KB / ${BUDGET.chunk}`)
  return { problems, line: `budget: ${shown.join(', ')}.` }
}

/** Fail the build when an item is over its budget. Runs after Vite writes index.html. */
export function budget(): Plugin {
  return {
    name: 'budget',
    apply: 'build',
    enforce: 'post',
    generateBundle(_options, bundle) {
      const { problems, line } = check(Object.values(bundle))
      if (problems.length) this.error(problems.join(' '))
      this.info(line)
    },
  }
}
