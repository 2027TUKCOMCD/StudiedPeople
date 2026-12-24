// `node --test tests/web/unit/`는 디렉터리를 모듈 하나(index.js)로 실행한다(Node 26).
// 그래서 여기서 이 디렉터리의 *.test.mjs를 모두 불러온다. 파일 하나만 돌릴 때는 node --test tests/web/unit/live.test.mjs
import fs from 'node:fs';
import { fileURLToPath } from 'node:url';

const dir = new URL('./', import.meta.url);
for (const name of fs.readdirSync(fileURLToPath(dir)).filter((n) => /\.test\.m?js$/.test(n)).sort()) {
  await import(new URL(name, dir));
}
