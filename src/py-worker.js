// 브라우저 안에서 Python 시뮬레이터(python/spoofguard)를 돌리는 워커. Pyodide(CPython→WebAssembly)를 쓴다.
// 화면이 멈추지 않도록 계산은 모두 여기서 한다.
const PYODIDE_URL = 'https://cdn.jsdelivr.net/pyodide/v0.26.4/full/';
// 브라우저에서 쓰는 시뮬레이터 모듈과 AIS 샘플. 서버·로그 변환 모듈은 필요 없다.
const FILES = ['__init__.py', 'sim.py', 'scenarios.py', 'sweep.py', 'colreg.py', 'avoidance.py', 'ais.py',
  'detectors.py', 'ml.py', 'calibrate.py', 'environment.py', 'dynamics.py', 'detector_params.json', 'ml_model.json',
  'samples/busan_approach.csv', 'samples/nyc_upper_bay.csv', 'samples/sf_golden_gate.csv',
  'charts/nyc_upper_bay.json', 'charts/sf_golden_gate.json'];
const FUNCS = { simulate: 'simulate_json', sweep: 'limit_curve_json' };

// 워커가 떴다는 신호. 이게 오지 않으면 화면은 곧바로 미리 계산한 데이터로 넘어간다.
const stage = (name) => postMessage({ type: 'stage', name });
stage('pyodide');

async function boot() {
  importScripts(`${PYODIDE_URL}pyodide.js`);
  const py = await loadPyodide({ indexURL: PYODIDE_URL });
  stage('numpy');
  await py.loadPackage('numpy');
  stage('spoofguard');
  py.FS.mkdirTree('/home/pyodide/spoofguard/samples');
  py.FS.mkdirTree('/home/pyodide/spoofguard/charts');
  for (const name of FILES) {
    const res = await fetch(new URL(`../python/spoofguard/${name}`, self.location.href));
    if (!res.ok) throw new Error(`${name}을(를) 불러오지 못했습니다 (HTTP ${res.status})`);
    py.FS.writeFile(`/home/pyodide/spoofguard/${name}`, await res.text());
  }
  py.runPython('import sys, json\nsys.path.insert(0, "/home/pyodide")\nimport spoofguard');
  return py;
}

const ready = boot();
ready.then(
  (py) => postMessage({ type: 'ready', python: py.runPython('sys.version.split()[0]'), pyodide: py.version }),
  (err) => postMessage({ type: 'failed', error: String(err?.message ?? err) }),
);

onmessage = async (e) => {
  const { id, kind, params } = e.data;
  try {
    const py = await ready;
    const t0 = performance.now();
    py.globals.set('_params', JSON.stringify(params));
    const json = py.runPython(`spoofguard.${FUNCS[kind]}(**json.loads(_params))`);
    postMessage({ id, ok: true, json, ms: performance.now() - t0 });
  } catch (err) {
    postMessage({ id, ok: false, error: String(err?.message ?? err) });
  }
};
