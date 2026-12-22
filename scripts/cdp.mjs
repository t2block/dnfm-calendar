// Minimal Chrome DevTools Protocol helper (Node >= 22, needs google-chrome).
// The DNFM site is behind a Cloudflare browser check, so plain HTTP clients get 403.
// We open the site in a real headless Chrome once, then call the site's own public
// JSON endpoints (the same ones the board page uses) from inside that page.
import { spawn } from 'node:child_process';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36';
const sleep = ms => new Promise(r => setTimeout(r, ms));

export class Browser {
  async start() {
    this.port = 9300 + Math.floor(Math.random() * 600);
    this.profile = mkdtempSync(join(tmpdir(), 'dnfm-chrome-'));
    this.chrome = spawn(process.env.CHROME || 'google-chrome', [
      '--headless=new', '--no-sandbox', '--disable-gpu', '--disable-dev-shm-usage',
      `--user-agent=${UA}`, `--remote-debugging-port=${this.port}`,
      `--user-data-dir=${this.profile}`, '--no-first-run', 'about:blank'], { stdio: 'ignore' });
    let wsUrl;
    for (let i = 0; i < 60 && !wsUrl; i++) {
      try { wsUrl = (await (await fetch(`http://127.0.0.1:${this.port}/json/version`)).json()).webSocketDebuggerUrl; }
      catch { await sleep(500); }
    }
    if (!wsUrl) throw new Error('Chrome did not start');
    this.ws = new WebSocket(wsUrl);
    await new Promise((res, rej) => { this.ws.onopen = res; this.ws.onerror = rej; });
    this.id = 0; this.pending = new Map();
    this.ws.onmessage = e => {
      const m = JSON.parse(e.data);
      if (m.id && this.pending.has(m.id)) {
        const p = this.pending.get(m.id); this.pending.delete(m.id);
        m.error ? p.rej(new Error(JSON.stringify(m.error))) : p.res(m.result);
      }
    };
    const { targetId } = await this.send('Target.createTarget', { url: 'about:blank' });
    this.sessionId = (await this.send('Target.attachToTarget', { targetId, flatten: true })).sessionId;
    await this.send('Page.enable', {}, this.sessionId);
    await this.send('Runtime.enable', {}, this.sessionId);
    return this;
  }
  send(method, params = {}, sessionId) {
    return new Promise((res, rej) => {
      const i = ++this.id; this.pending.set(i, { res, rej });
      this.ws.send(JSON.stringify({ id: i, method, params, sessionId }));
    });
  }
  async eval(expr) {
    const r = await this.send('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true }, this.sessionId);
    if (r.exceptionDetails) throw new Error(JSON.stringify(r.exceptionDetails));
    return r.result.value;
  }
  async openSite() {
    await this.send('Page.navigate', { url: 'https://dnfm.nexon.com/News/Notice' }, this.sessionId);
    let title = '';
    for (let i = 0; i < 60; i++) {
      await sleep(1000);
      try {
        if (await this.eval(`document.readyState === 'complete' && !!document.querySelector('#board_list_wrap')`)) return;
        title = await this.eval('document.title');
      } catch { /* navigation in progress */ }
    }
    throw new Error('Notice board did not load (Cloudflare check not passed?). Title: ' + title);
  }
  async get(path) {
    const out = await this.eval(`fetch(${JSON.stringify(path)}, {credentials:'include'}).then(async r => r.status + '\\n' + await r.text())`);
    const nl = out.indexOf('\n');
    return { status: Number(out.slice(0, nl)), body: out.slice(nl + 1) };
  }
  async getJson(path) {
    const r = await this.get(path);
    if (r.status !== 200) throw new Error(`HTTP ${r.status} for ${path}`);
    return JSON.parse(r.body);
  }
  close() {
    try { this.ws?.close(); } catch {}
    try { this.chrome?.kill('SIGKILL'); } catch {}
    try { rmSync(this.profile, { recursive: true, force: true }); } catch {}
  }
}
