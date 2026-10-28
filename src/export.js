// 내보내기: 파일 내려받기와 클립보드 복사.

// Claude 아티팩트 화면(claudeusercontent.com의 샌드박스 iframe)은 내려받기를 막는다.
function downloadsBlocked() {
  try {
    return globalThis.location?.hostname?.endsWith('claudeusercontent.com') ?? false;
  } catch {
    return true;
  }
}

// 텍스트를 파일로 내려받는다. 막힌 환경이거나 실패하면 false(화면은 복사하기를 권하면 된다).
export function downloadText(filename, text, mime = 'text/plain;charset=utf-8') {
  if (downloadsBlocked()) return false;
  try {
    const url = URL.createObjectURL(new Blob([text], { type: mime }));
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.style.display = 'none';
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    return true;
  } catch {
    return false;
  }
}

// 클립보드에 복사한다. Clipboard API가 없거나 거부되면 textarea + execCommand로 한 번 더 해 본다.
export async function copyText(text) {
  try {
    if (globalThis.navigator?.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // 권한 거부(iframe 등) → 아래 방법으로
  }
  try {
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.setAttribute('readonly', '');
    ta.style.position = 'fixed';
    ta.style.top = '-1000px';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.select();
    const ok = document.execCommand('copy');
    ta.remove();
    return !!ok;
  } catch {
    return false;
  }
}
