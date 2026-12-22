// Downloads DNFM board data into a JSON snapshot.
// Boards: 공지사항>점검 (Notice, headline 1127), 이벤트 (Event, 진행중 1094 / 종료 1095),
//         칸나의 상점 (Store, 판매중 1092 / 판매종료 1093).
import { Browser } from './cdp.mjs';
import { writeFileSync, mkdirSync } from 'node:fs';

const BOARDS = [
  { key: 'maintenance', board: 'Notice', headlineId: 1127, label: '점검' },
  { key: 'event_ongoing', board: 'Event', headlineId: 1094, label: '진행중이벤트' },
  { key: 'event_ended', board: 'Event', headlineId: 1095, label: '종료이벤트' },
  { key: 'store_selling', board: 'Store', headlineId: 1092, label: '판매중' },
  { key: 'store_ended', board: 'Store', headlineId: 1093, label: '판매종료' },
];

const outDir = process.argv[2] || 'data';
mkdirSync(`${outDir}/views`, { recursive: true });
const browser = await new Browser().start();
try {
  await browser.openSite();
  const snapshot = { fetchedAt: new Date().toISOString(), boards: {} };
  for (const b of BOARDS) {
    const all = [];
    let key = null, no = null, pages = 1, total = null;
    for (let p = 1; p <= pages; p++) {
      let q = `PageNo=${p}&headlineId=${b.headlineId}`;
      if (p > 1) q += `&blockStartKey=${(key || []).join(',')}&blockStartNo=${no}&blockSize=10`;
      const d = await browser.getJson(`/News/${b.board}/GetThreads?${q}`);
      if (p === 1) { pages = d.totalPages || 1; total = d.totalElements; }
      key = d.blockStartKey; no = d.blockStartNo;
      const threads = d.threads || [];
      if (!threads.length) break;
      for (const t of threads) all.push({
        threadId: t.threadId, headlineId: t.headlineId, title: t.title, tags: t.tags,
        isSticky: t.isSticky, createDate: t.createDate, externalLink: t.externalLink,
      });
    }
    const uniq = new Set(all.map(t => t.threadId)).size;
    console.log(`${b.board}/${b.label}: total=${total} pages=${pages} got=${all.length} unique=${uniq}`);
    if (total && uniq < total * 0.95) throw new Error(`Incomplete list for ${b.key}: ${uniq}/${total}`);
    snapshot.boards[b.key] = { ...b, total, threads: all };
  }
  writeFileSync(`${outDir}/threads.json`, JSON.stringify(snapshot));
} finally {
  browser.close();
}
