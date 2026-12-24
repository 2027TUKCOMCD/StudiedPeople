import { test, describe, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import { downloadText, copyText } from '../../../src/export.js';

// Node에는 document·location이 없으므로 필요한 만큼만 흉내 낸다
const saved = {};
function stub(name, value) {
  if (!(name in saved)) saved[name] = Object.getOwnPropertyDescriptor(globalThis, name) ?? null;
  Object.defineProperty(globalThis, name, { value, configurable: true, writable: true });
}
afterEach(() => {
  for (const [name, desc] of Object.entries(saved)) {
    if (desc) Object.defineProperty(globalThis, name, desc);
    else delete globalThis[name];
    delete saved[name];
  }
});

function fakeDocument({ execOk = true } = {}) {
  const made = [];
  const body = { children: [], appendChild(el) { this.children.push(el); el.parent = this; } };
  const doc = {
    made, body, copied: null,
    createElement(tag) {
      const el = {
        tag, style: {}, attrs: {}, clicked: 0, value: '',
        setAttribute(k, v) { this.attrs[k] = v; },
        click() { this.clicked += 1; },
        select() { doc.selected = this.value; },
        remove() { body.children.splice(body.children.indexOf(this), 1); },
      };
      made.push(el);
      return el;
    },
    execCommand(cmd) {
      if (cmd !== 'copy' || !execOk) return false;
      doc.copied = doc.selected;
      return true;
    },
  };
  return doc;
}

describe('downloadText', () => {
  test('임시 <a download>를 눌러 내려받고 true', async () => {
    const doc = fakeDocument();
    stub('document', doc);
    stub('location', { hostname: 'localhost' });
    let blob = null;
    const orig = URL.createObjectURL;
    URL.createObjectURL = (b) => { blob = b; return 'blob:fake'; };
    try {
      assert.equal(downloadText('log.csv', 'a,b\n1,2\n', 'text/csv;charset=utf-8'), true);
    } finally {
      URL.createObjectURL = orig;
    }
    const a = doc.made[0];
    assert.equal(a.tag, 'a');
    assert.equal(a.download, 'log.csv');
    assert.equal(a.href, 'blob:fake');
    assert.equal(a.clicked, 1);
    assert.equal(doc.body.children.length, 0); // 눌렀으면 치운다
    assert.equal(blob.type, 'text/csv;charset=utf-8');
    assert.equal(await blob.text(), 'a,b\n1,2\n');
  });

  test('Claude 아티팩트 화면(claudeusercontent.com)에서는 false', () => {
    const doc = fakeDocument();
    stub('document', doc);
    stub('location', { hostname: 'abc123.claudeusercontent.com' });
    assert.equal(downloadText('log.json', '{}'), false);
    assert.equal(doc.made.length, 0);
  });

  test('document가 없는 등 실패하면 false', () => {
    stub('location', { hostname: 'localhost' });
    stub('document', undefined);
    assert.equal(downloadText('log.json', '{}'), false);
  });
});

describe('copyText', () => {
  test('Clipboard API를 쓴다', async () => {
    let got = null;
    stub('navigator', { clipboard: { writeText: async (t) => { got = t; } } });
    assert.equal(await copyText('복사할 글'), true);
    assert.equal(got, '복사할 글');
  });

  test('Clipboard가 거부되면 textarea + execCommand로', async () => {
    const doc = fakeDocument();
    stub('document', doc);
    stub('navigator', { clipboard: { writeText: async () => { throw new Error('denied'); } } });
    assert.equal(await copyText('대신 복사'), true);
    assert.equal(doc.copied, '대신 복사');
    assert.equal(doc.body.children.length, 0);
  });

  test('둘 다 안 되면 false', async () => {
    stub('document', fakeDocument({ execOk: false }));
    stub('navigator', {});
    assert.equal(await copyText('x'), false);
    stub('document', undefined);
    assert.equal(await copyText('x'), false);
  });
});
