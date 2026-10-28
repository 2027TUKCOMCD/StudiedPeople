// #wasmcheck 진단(메인 쪽): 아티팩트 화면에서 Pyodide에 필요한 기능이 허용되는지 확인하고 화면 위에 표로 보여 준다.
const WASM = new Uint8Array([0, 97, 115, 109, 1, 0, 0, 0, 1, 7, 1, 96, 2, 127, 127, 1, 127, 3, 2, 1, 0, 7, 7, 1, 3, 97, 100, 100,
  0, 0, 10, 9, 1, 7, 0, 32, 0, 32, 1, 106, 11]);
const LIMIT = 6000;

const withTimeout = (p) => Promise.race([p, new Promise((_, rej) => setTimeout(() => rej(new Error(`응답 없음(${LIMIT / 1000}초)`)), LIMIT))]);

async function check(name, fn) {
  try {
    const detail = await withTimeout(Promise.resolve().then(fn));
    return { name, ok: true, detail: String(detail ?? '') };
  } catch (err) {
    return { name, ok: false, detail: String(err?.message ?? err) };
  }
}

const panel = document.createElement('section');
panel.id = 'wasmcheckPanel';
panel.setAttribute('aria-label', 'WebAssembly 진단');
panel.style.cssText = 'position:fixed;inset:8px 8px auto 8px;z-index:50;max-height:80vh;overflow:auto;padding:12px 14px;'
  + 'background:var(--surface);color:var(--ink);border:2px solid var(--ink);border-radius:10px;font:13px/1.45 var(--font-ui);';
panel.innerHTML = '<b>WebAssembly 진단</b> <span id="wasmcheckState">확인 중…</span><table id="wasmcheckTable" style="width:100%;margin-top:6px;border-collapse:collapse"></table>';
document.body.appendChild(panel);

const rows = [];
function render(state) {
  document.getElementById('wasmcheckState').textContent = state;
  document.getElementById('wasmcheckTable').innerHTML = rows.map((r) =>
    `<tr><td style="padding:3px 8px 3px 0;white-space:nowrap">${r.ok ? '✅' : '❌'} ${r.name}</td>`
    + `<td style="padding:3px 0;color:var(--ink-2);font-family:var(--font-data);font-size:12px">${r.detail.replace(/</g, '&lt;')}</td></tr>`).join('');
}

const here = (p) => new URL(p, import.meta.url).href;
rows.push({ name: '위치', ok: true, detail: `${location.origin} · crossOriginIsolated=${self.crossOriginIsolated}` });
rows.push(await check('메인: WebAssembly.instantiate(바이트)', async () => {
  const { instance } = await WebAssembly.instantiate(WASM);
  return `add(2,3) = ${instance.exports.add(2, 3)}`;
}));
rows.push(await check('메인: new Function (eval류)', () => `결과 ${new Function('return 41 + 1')()}`));
rows.push(await check('메인: 같은 아티팩트 파일 fetch', async () => {
  const r = await fetch(here('../data/curve/headon.json'));
  return `HTTP ${r.status}, ${(await r.text()).length}자`;
}));
rows.push(await check('메인: fetch(jsDelivr /npm/ pyodide-lock.json)', async () => {
  const r = await fetch('https://cdn.jsdelivr.net/npm/pyodide@0.26.4/pyodide-lock.json');
  return `HTTP ${r.status}`;
}));
rows.push(await check('메인: import(jsDelivr /npm/ pyodide.mjs)', async () => {
  const m = await import('https://cdn.jsdelivr.net/npm/pyodide@0.26.4/pyodide.mjs');
  return `loadPyodide ${typeof m.loadPyodide}`;
}));
render('워커 확인 중…');
await new Promise((resolve) => {
  const w = new Worker(here('./wasmcheck-worker.js'));
  const timer = setTimeout(() => { rows.push({ name: '워커 결과', ok: false, detail: '응답 없음(20초)' }); resolve(); }, 20000);
  w.onmessage = (e) => { clearTimeout(timer); rows.push(...e.data); resolve(); };
  w.onerror = (e) => { clearTimeout(timer); rows.push({ name: '워커 결과', ok: false, detail: e.message || '워커 오류' }); resolve(); };
  w.postMessage('go');
});
render('완료');
window.__wasmcheck = rows;
