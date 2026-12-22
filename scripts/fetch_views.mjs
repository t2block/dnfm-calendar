// Downloads post pages whose period is not available in the list (tags),
// and caches the post body HTML under data/views so it is fetched only once.
import { Browser } from './cdp.mjs';
import { readFileSync, writeFileSync, mkdirSync, existsSync } from 'node:fs';

const dataDir = process.argv[2] || 'data';
const jobs = JSON.parse(readFileSync(process.argv[3] || `${dataDir}/view_jobs.json`, 'utf8'));
mkdirSync(`${dataDir}/views`, { recursive: true });
const todo = jobs.filter(([b, id]) => !existsSync(`${dataDir}/views/${b}_${id}.html`));
console.log(`views needed: ${jobs.length}, to download: ${todo.length}`);
if (!todo.length) process.exit(0);
const browser = await new Browser().start();
let failed = 0;
try {
  await browser.openSite();
  for (const [b, id] of todo) {
    let ok = false;
    for (let attempt = 0; attempt < 3 && !ok; attempt++) {
      try {
        const r = await browser.get(`/News/${b}/View/${id}`);
        if (r.status !== 200) throw new Error('HTTP ' + r.status);
        const i = r.body.indexOf('<div class="board__post-contents"');
        if (i < 0) throw new Error('post body not found');
        // keep header (title/date) + body only, to keep the cache small
        const h = r.body.indexOf('board--common-postview');
        writeFileSync(`${dataDir}/views/${b}_${id}.html`, r.body.slice(h >= 0 ? h : 0));
        ok = true;
      } catch (e) {
        if (attempt === 2) { console.log(`failed ${b}/${id}: ${e.message}`); failed++; }
      }
    }
  }
} finally {
  browser.close();
}
if (failed) console.log(`WARNING: ${failed} post pages could not be downloaded`);
