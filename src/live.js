// 실시간 연결: WebSocket 클라이언트와, 메시지를 받아 v2 로그를 키우는 빌더.
// 메시지 모양은 docs/design-v2.md §3. 서버는 python -m spoofguard serve --follow 파일.ndjson(기본 ws://127.0.0.1:8766)으로,
// 브라우저 밖 프로그램이 쓰는 NDJSON 파일을 받기만 한다(클라이언트가 보내는 요청은 없다).
import { LogBuilder, SCHEMA } from './logfmt.js';

export { SCHEMA };

// 메시지(서버 스트림이든 NDJSON 줄이든)를 push로 넣으면 log가 점점 자란다.
//   const b = new LiveLogBuilder();  b.push(msg);  b.log → v2 로그(프레임 진행 중), b.done → end를 받았는지
// 새 meta가 오면 처음부터 다시 쌓는다. log는 다음 push 전까지 같은 객체이고, 프레임이 0~1개일 수도 있다.
export class LiveLogBuilder extends LogBuilder {}

const OPEN = 1;
const CONNECT_TIMEOUT_MS = 5000;
const isObj = (v) => v !== null && typeof v === 'object' && !Array.isArray(v);

export class LiveClient {
  // 콜백: onStatus(status, detail) — status는 'connecting' | 'open' | 'streaming' | 'closed' | 'error'
  //       onMeta/onStep/onEvent/onEnd(msg), onError(Error) — 서버 error 메시지나 읽지 못한 메시지
  //       onHello(msg), onMessage(msg) — 받은 메시지 전부(빌더에 바로 넣을 때 편하다)
  // WebSocket(테스트용 대체 구현), timeoutMs(연결 제한 시간)도 같은 객체로 받는다.
  constructor(url, { onStatus, onMeta, onStep, onEvent, onEnd, onError, onHello, onMessage, WebSocket: WS, timeoutMs } = {}) {
    this.url = url;
    this.handlers = { onStatus, onMeta, onStep, onEvent, onEnd, onError, onHello, onMessage };
    this.WS = WS ?? globalThis.WebSocket;
    this.timeoutMs = timeoutMs ?? CONNECT_TIMEOUT_MS;
    this.ws = null;
    this.status = 'closed';
    this.hello = null;
    this._closing = false;
  }

  _call(name, ...args) {
    try {
      this.handlers[name]?.(...args);
    } catch (err) {
      console.error(err); // 화면 쪽 콜백 오류 때문에 스트림이 멈추지 않게 한다
    }
  }

  _setStatus(status, detail) {
    this.status = status;
    this._call('onStatus', status, detail);
  }

  get connected() {
    return !!this.ws && this.ws.readyState === OPEN;
  }

  connect() {
    if (this.connected) return Promise.resolve();
    if (typeof this.WS !== 'function') return Promise.reject(new Error('이 환경에서는 WebSocket을 쓸 수 없습니다'));
    this._closing = false;
    this._setStatus('connecting');
    return new Promise((resolve, reject) => {
      let settled = false;
      const failEarly = (text) => {
        if (settled) return;
        settled = true;
        clearTimeout(timer);
        this._setStatus('error', text);
        reject(new Error(text));
      };
      let ws;
      try {
        ws = new this.WS(this.url);
      } catch {
        this.ws = null;
        settled = true;
        const text = `주소가 올바르지 않습니다: ${this.url}`;
        this._setStatus('error', text);
        reject(new Error(text));
        return;
      }
      this.ws = ws;
      const timer = setTimeout(() => {
        failEarly(`${this.url}에 연결하지 못했습니다 (응답 없음)`);
        try { ws.close(); } catch { /* 이미 닫힘 */ }
      }, this.timeoutMs);

      ws.addEventListener('open', () => {
        if (settled) return;
        settled = true;
        clearTimeout(timer);
        this._setStatus('open');
        resolve();
      });
      ws.addEventListener('message', (ev) => this._onMessage(ev.data));
      ws.addEventListener('error', () => {
        if (!settled) failEarly(`${this.url}에 연결하지 못했습니다. 서버(python -m spoofguard serve)가 켜져 있는지 확인하세요`);
        else if (!this._closing) this._setStatus('error', '연결에 문제가 생겼습니다');
      });
      ws.addEventListener('close', (ev) => {
        if (this.ws === ws) this.ws = null;
        if (!settled) {
          failEarly(`${this.url}에 연결하지 못했습니다 (코드 ${ev.code})`);
          return;
        }
        if (this._closing || this.status !== 'error') this._setStatus('closed', ev.code);
      });
    });
  }

  _onMessage(data) {
    if (typeof data !== 'string') return;
    let msg;
    try {
      msg = JSON.parse(data);
    } catch {
      this._call('onError', new Error('서버 메시지를 읽지 못했습니다 (JSON이 아님)'));
      return;
    }
    if (!isObj(msg)) return;
    this._call('onMessage', msg);
    switch (msg.type) {
      case 'hello':
        this.hello = msg;
        this._call('onHello', msg);
        break;
      case 'meta':
        this._setStatus('streaming');
        this._call('onMeta', msg);
        break;
      case 'step':
        this._call('onStep', msg);
        break;
      case 'event':
        this._call('onEvent', msg);
        break;
      case 'end':
        this._call('onEnd', msg);
        if (this.status === 'streaming') this._setStatus('open');
        break;
      case 'error':
        this._call('onError', new Error(typeof msg.message === 'string' ? msg.message : '서버에서 오류가 났습니다'));
        break;
      default:
        break;
    }
  }

  close() {
    this._closing = true;
    if (this.ws) {
      try { this.ws.close(1000); } catch { /* 이미 닫힘 */ }
    } else if (this.status !== 'closed') {
      this._setStatus('closed');
    }
  }
}
