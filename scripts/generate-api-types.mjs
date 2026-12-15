import { spawnSync } from 'node:child_process'
import { dirname, join, relative } from 'node:path'
import { fileURLToPath } from 'node:url'

const scriptsDirectory = dirname(fileURLToPath(import.meta.url))
const repositoryRoot = dirname(scriptsDirectory)
const frontendDirectory = join(repositoryRoot, 'frontend')
const generator = join(
  frontendDirectory,
  'node_modules',
  'openapi-typescript',
  'bin',
  'cli.js',
)
const contract = join(repositoryRoot, 'contracts', 'openapi', 'openapi.json')
const output = join(frontendDirectory, 'types', 'generated-api.ts')
const result = spawnSync(process.execPath, [generator, contract, '-o', output], {
  cwd: frontendDirectory,
  stdio: 'inherit',
})

if (result.error) throw result.error
if (result.status !== 0) process.exit(result.status ?? 1)
console.log(`Generated ${relative(repositoryRoot, output)} from contracts/openapi/openapi.json`)
