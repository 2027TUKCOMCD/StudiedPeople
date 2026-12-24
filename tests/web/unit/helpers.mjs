// 단위 테스트 공용: 고정 데이터 읽기, 가상환경 Python 찾기.
import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

export const HERE = path.dirname(fileURLToPath(import.meta.url));
export const ROOT = path.resolve(HERE, '../../..');
export const FIX = path.join(HERE, 'fixtures');
export const PY = path.join(ROOT, '.venv', 'bin', 'python');
export const PY_CWD = path.join(ROOT, 'python');

export const readFixture = (name) => fs.readFileSync(path.join(FIX, name), 'utf8');
export const fixtureJson = (name) => JSON.parse(readFixture(name));
export const fixtureMessages = (name) => readFixture(name).split('\n').filter((s) => s.trim()).map((s) => JSON.parse(s));

// 가상환경 Python이 있고 import가 되면 true. 없으면 그 테스트는 건너뛴다.
export function pythonHas(...modules) {
  if (!fs.existsSync(PY)) return false;
  const r = spawnSync(PY, ['-c', modules.map((m) => `import ${m}`).join('; ')], { cwd: PY_CWD, encoding: 'utf8' });
  return r.status === 0;
}

export function runPython(code, { maxBuffer = 64 * 1024 * 1024 } = {}) {
  const r = spawnSync(PY, ['-c', code], { cwd: PY_CWD, encoding: 'utf8', maxBuffer });
  if (r.status !== 0) throw new Error(`Python 실패: ${r.stderr}`);
  return r.stdout;
}
