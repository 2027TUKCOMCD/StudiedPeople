// Python 엔진(Pyodide 워커)과 주고받는 창구.
// 엔진을 쓸 수 없으면(오프라인, 스크립트 차단 등) ready가 실패하고, 화면은 미리 계산한 데이터로 돌아간다.
const START_TIMEOUT_MS = 6000;  // 워커가 아예 뜨지 않는 환경은 빨리 포기한다
const BOOT_TIMEOUT_MS = 90000;  // Pyodide·numpy 내려받기는 느린 망에서 오래 걸릴 수 있다

export function createEngine({ onStage, unavailable = null } = {}) {
  const pending = new Map();
  let worker = null;
  let seq = 0;

  const ready = new Promise((resolve, reject) => {
    if (unavailable) {
      reject(new Error(unavailable));
      return;
    }
    try {
      worker = new Worker(new URL('./py-worker.js', import.meta.url));
    } catch (err) {
      reject(err);
      return;
    }
    let timer = setTimeout(() => reject(new Error('Python 엔진 워커가 시작되지 않았습니다')), START_TIMEOUT_MS);
    worker.onmessage = (e) => {
      const m = e.data;
      if (m.type === 'stage') {
        if (m.name === 'pyodide') {
          clearTimeout(timer);
          timer = setTimeout(() => reject(new Error('Python 엔진이 제시간에 준비되지 않았습니다')), BOOT_TIMEOUT_MS);
        }
        onStage?.(m.name);
        return;
      }
      if (m.type === 'ready') { clearTimeout(timer); resolve(m); return; }
      if (m.type === 'failed') { clearTimeout(timer); reject(new Error(m.error)); return; }
      const p = pending.get(m.id);
      if (!p) return;
      pending.delete(m.id);
      if (m.ok) p.resolve({ data: JSON.parse(m.json), ms: m.ms });
      else p.reject(new Error(m.error));
    };
    worker.onerror = (e) => {
      clearTimeout(timer);
      reject(new Error(e.message || 'Python 엔진 워커를 시작하지 못했습니다'));
    };
  });

  const call = (kind, params) => ready.then(() => new Promise((resolve, reject) => {
    const id = ++seq;
    pending.set(id, { resolve, reject });
    worker.postMessage({ id, kind, params });
  }));

  return { ready, call };
}
