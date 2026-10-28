// #wasmcheck 진단(워커 쪽). 각 항목을 시간 제한 안에서 시도하고 결과를 돌려준다.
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

onmessage = async () => {
  const here = (p) => new URL(p, self.location.href).href;
  const out = [];
  out.push(await check('워커: WebAssembly.instantiate(바이트)', async () => {
    const { instance } = await WebAssembly.instantiate(WASM);
    return `add(2,3) = ${instance.exports.add(2, 3)}`;
  }));
  out.push(await check('워커: new Function (eval류)', () => `결과 ${new Function('return 41 + 1')()}`));
  out.push(await check('워커: 같은 아티팩트 파일 fetch', async () => {
    const r = await fetch(here('../data/curve/headon.json'));
    return `HTTP ${r.status}, ${(await r.text()).length}자`;
  }));
  out.push(await check('워커: 같은 아티팩트 .wasm instantiateStreaming', async () => {
    const r = await fetch(here('./wasmcheck.wasm'));
    const type = r.headers.get('content-type');
    try {
      const { instance } = await WebAssembly.instantiateStreaming(r.clone(), {});
      return `add = ${instance.exports.add(20, 22)} (${type})`;
    } catch (err) {
      const { instance } = await WebAssembly.instantiate(await r.arrayBuffer(), {});
      return `스트리밍 실패(${err.message}) → arrayBuffer로 성공 add = ${instance.exports.add(20, 22)} (${type})`;
    }
  }));
  out.push(await check('워커: importScripts(같은 아티팩트)', () => {
    importScripts(here('./wasmcheck-dummy.js'));
    return `값 ${self.__wasmcheckDummy}`;
  }));
  out.push(await check('워커: importScripts(jsDelivr /npm/ pyodide.js)', () => {
    importScripts('https://cdn.jsdelivr.net/npm/pyodide@0.26.4/pyodide.js');
    return `loadPyodide ${typeof self.loadPyodide}`;
  }));
  out.push(await check('워커: importScripts(jsDelivr /pyodide/ 전용 경로)', () => {
    importScripts('https://cdn.jsdelivr.net/pyodide/v0.26.4/full/pyodide.js');
    return 'ok';
  }));
  out.push(await check('워커: fetch(jsDelivr /npm/ pyodide-lock.json)', async () => {
    const r = await fetch('https://cdn.jsdelivr.net/npm/pyodide@0.26.4/pyodide-lock.json');
    return `HTTP ${r.status}`;
  }));
  postMessage(out);
};
