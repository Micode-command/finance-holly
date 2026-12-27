// 執行期驗證：App 要先開著 (./dev.sh)。用法：node scripts/verify.mjs
// 用手機和電腦尺寸打開首頁，檢查新區塊有資料、沒有超出畫面、沒有瀏覽器錯誤，截圖放 證據/
import { spawn } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const URL_ = process.env.APP_URL ?? "http://localhost:3000", PORT = 9335;
const out = join(import.meta.dirname, "../證據");
const profile = mkdtempSync(join(tmpdir(), "finance-verify-"));
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
mkdirSync(out, { recursive: true });
const chrome = spawn("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
  ["--headless=new", `--remote-debugging-port=${PORT}`, `--user-data-dir=${profile}`, "--no-first-run", "about:blank"], { stdio: "ignore" });
const finish = async (code) => {
  const gone = new Promise((r) => chrome.once("exit", r));
  chrome.kill();
  await gone;
  rmSync(profile, { recursive: true, force: true, maxRetries: 5 });
  process.exit(code);
};
setTimeout(() => { console.log("✗ 超過 80 秒沒跑完。怎麼修：確認 ./dev.sh 有在執行、後端抓得到數據"); finish(1); }, 80_000);

const READY = `document.querySelectorAll("#accuracy li").length >= 6 && document.querySelectorAll("#watchlist li a").length > 0 && !!document.querySelector("section[aria-live]")`;
const MEASURE = `(() => {
  const bad = [];
  if (!(${READY})) bad.push("可信度、觀察名單或開盤狀態沒有載入");
  if (document.documentElement.scrollWidth > innerWidth + 1) bad.push("整頁可以左右捲動：有東西超出畫面");
  for (const e of document.querySelectorAll("#accuracy *, #watchlist *")) {
    const r = e.getBoundingClientRect(), name = (e.innerText || e.tagName).slice(0, 20);
    if (r.width && r.right > innerWidth + 1) bad.push("超出畫面：" + name);
    if ([...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim()) && parseFloat(getComputedStyle(e).fontSize) < 12) bad.push("字小於 12px：" + name);
  }
  if (/NaN|undefined|null%/.test(document.querySelector("main").innerText)) bad.push("畫面出現 NaN / undefined / null");
  return [...new Set(bad)];
})()`;

async function check(label, width, height, mobile) {
  const tab = await (await fetch(`http://127.0.0.1:${PORT}/json/new?about:blank`, { method: "PUT" })).json();
  const ws = new WebSocket(tab.webSocketDebuggerUrl);
  await new Promise((r) => (ws.onopen = r));
  let id = 0;
  const waiting = {}, errors = [];
  ws.onmessage = ({ data }) => {
    const m = JSON.parse(data);
    if (m.id) waiting[m.id](m.result ?? {});
    else if (m.method === "Runtime.exceptionThrown") errors.push("瀏覽器錯誤：" + m.params.exceptionDetails.text);
  };
  const send = (method, params = {}) => new Promise((r) => { waiting[++id] = r; ws.send(JSON.stringify({ id, method, params })); });
  const run = async (expression) => (await send("Runtime.evaluate", { expression, returnByValue: true })).result?.value;
  await send("Runtime.enable");
  await send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: mobile ? 2 : 1, mobile });
  await send("Page.navigate", { url: URL_ });
  for (let i = 0; i < 240 && !(await run(READY)); i++) await sleep(250);
  await sleep(1500);
  for (const [name, selector] of [["首頁", "body"], ["開盤", "section[aria-live]"], ["可信度", "#accuracy"], ["觀察名單", "#watchlist"]]) {
    await run(`document.querySelector('${selector}')?.scrollIntoView({ block: "start", behavior: "instant" })`);
    await sleep(900);
    const shot = await send("Page.captureScreenshot", { format: "png" });
    writeFileSync(join(out, `${label}-${name}.png`), Buffer.from(shot.data, "base64"));
  }
  const bad = [...((await run(MEASURE)) ?? ["量測失敗"]), ...errors];
  console.log(bad.length ? `✗ ${label}\n  ${bad.join("\n  ")}` : `✓ ${label}`);
  return bad.length === 0;
}

for (let i = 0; i < 40; i++) {
  if (await fetch(`http://127.0.0.1:${PORT}/json/version`).then(() => true, () => false)) break;
  await sleep(250);
}
const ok = await Promise.all([check("手機", 390, 844, true), check("電腦", 1440, 900, false)]);
await finish(ok.every(Boolean) ? 0 : 1);
