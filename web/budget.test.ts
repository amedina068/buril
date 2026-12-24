// @vitest-environment node
import { randomBytes } from 'node:crypto'
import { expect, test } from 'vitest'
import { check, type BuildFile } from './budget'

const KB = 1000
// Random bytes do not compress. Thus the gzip size of their base64 text is a little more than kb.
const code = (kb: number) => randomBytes(kb * KB).toString('base64')
const chunk = (fileName: string, kb: number, isEntry = false, imports: string[] = []): BuildFile =>
  ({ type: 'chunk', fileName, code: code(kb), isEntry, imports })
const asset = (fileName: string, source: string | Uint8Array): BuildFile => ({ type: 'asset', fileName, source })
const html = '<!doctype html><script type="module" src="/assets/index.js"></script>'

test('a build in the budget has no problems, and the line gives each size', () => {
  const files = [chunk('index.js', 60, true, ['vendor.js']), chunk('vendor.js', 20), chunk('page.js', 10),
    asset('index.css', code(4)), asset('font.woff2', randomBytes(30 * KB)), asset('index.html', html)]
  const { problems, line } = check(files)
  expect(problems).toEqual([])
  expect(line).toMatch(/^budget: entry 80\.\d KB \/ 110, all JS 90\.\d KB \/ 140, largest lazy chunk 10\.\d KB \/ 25, CSS 4\.\d KB \/ 16, fonts 30\.\d KB \/ 80\.$/)
})

test('each item over its budget gives a problem', () => {
  const files = [chunk('index.js', 80, true, ['vendor.js']), chunk('vendor.js', 40), chunk('page.js', 30),
    asset('index.css', code(30)), asset('a.woff2', randomBytes(50 * KB)), asset('b.woff2', randomBytes(40 * KB))]
  const problems = check(files).problems.map((problem) => problem.split(' is ')[0])
  expect(problems).toEqual(['The entry chunk and its static imports', 'All JS', 'The lazy chunk page.js', 'The CSS', 'The fonts'])
})

test.each([
  '<style>p{color:red}</style>',
  '<p style="color:red">x</p>',
  '<script>alert(1)</script>',
  '<script type="module">import "/a.js"</script>',
])('an inline style or script in index.html is a problem: %s', (inline) => {
  const { problems } = check([asset('index.html', html + inline)])
  expect(problems).toEqual(['index.html has an inline style or script, which the CSP blocks.'])
})
