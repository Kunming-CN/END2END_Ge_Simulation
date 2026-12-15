// Publish the generated website from the existing checkout.
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { spawnSync } from 'node:child_process';
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const repo = 'Kunming-CN/END2END_Ge_Simulation';
const git = process.platform === 'win32' ? 'C:/Program Files/Git/cmd/git.exe' : 'git';
const python = process.env.SITE_PYTHON || (process.platform === 'win32' ? 'C:/Program Files/ParaView 6.1.1/bin/pvpython.exe' : 'python3');
process.env.PATH = path.dirname(git) + path.delimiter + process.env.PATH;
function run(exe, args, capture = false, allowFailure = false) {
  const r = spawnSync(exe, args, { cwd: root, encoding: 'utf8', stdio: capture ? 'pipe' : 'inherit' });
  if (r.error) throw r.error;
  if (r.status !== 0 && !allowFailure) throw new Error(`${path.basename(exe)} failed (${r.status}). ${r.stderr || ''}`);
  return r;
}

const buildOnly = process.argv.includes('--build-only') || process.argv.includes('--check-only');
if (!buildOnly) {
  const remote = run(git, ['remote', 'get-url', '--push', 'origin'], true).stdout.trim();
  if (!['https://github.com/' + repo, 'https://github.com/' + repo + '.git', 'git@github.com:' + repo + '.git'].includes(remote))
    throw new Error('Use the project origin to publish the website.');
  if (run(git, ['branch', '--show-current'], true).stdout.trim() !== 'main')
    throw new Error('Run Publish.cmd from main.');
}
run(python, ['-B', 'tools/build_site.py', '--restructure']);
if (!buildOnly) {
  run(git, ['add', '--', 'docs']);
  const change = run(git, ['diff', '--cached', '--quiet', '--', 'docs'], true, true);
  if (change.status === 1) run(git, ['commit', '--only', '-m', 'Update detector website', '--', 'docs']);
  else if (change.status !== 0) throw new Error('Cannot read staged website files.');
  run(git, ['push', 'origin', 'main']);
  console.log('Published website files to origin/main.');
}
