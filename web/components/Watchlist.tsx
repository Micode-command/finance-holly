"use client";

import { useEffect, useState } from "react";

import type { WatchStock } from "@/lib/types";

const day = (iso: string) => `${Number(iso.slice(5, 7))}/${Number(iso.slice(8, 10))}`;
const signed = (v: number) => `${v > 0 ? "+" : ""}${v}`;

function Stock({ s }: { s: WatchStock }) {
  const q = s.quarter;
  return (
    <li className="glass min-w-0 rounded-2xl p-5">
      <div className="flex items-baseline justify-between gap-2">
        <h3 className="font-semibold">{s.name} <span className="font-mono text-xs text-muted">{s.ticker}</span></h3>
        {s.nextEarnings && <span className="shrink-0 text-xs text-ink-2">下次財報 {day(s.nextEarnings)}</span>}
      </div>
      {q ? (
        <>
          <dl className="mt-3 flex gap-6">
            <div>
              <dt className="text-xs text-muted">營收比去年同季</dt>
              <dd className="font-mono text-xl font-semibold">{q.revenueYoY == null ? "無資料" : `${signed(q.revenueYoY)}%`}</dd>
            </div>
            <div>
              <dt className="text-xs text-muted">毛利率</dt>
              <dd className="font-mono text-xl font-semibold">{q.grossMargin == null ? "無資料" : `${q.grossMargin}%`}</dd>
              {q.grossMarginYearAgo != null && <dd className="text-xs text-muted">去年同季 {q.grossMarginYearAgo}%</dd>}
            </div>
          </dl>
          <p className="mt-1 text-xs text-muted">季度結束日 {q.quarterEnd}</p>
        </>
      ) : <p className="mt-3 text-sm text-ink-2">財報暫時抓不到。</p>}
      <ul className="mt-3 space-y-2 border-t border-hairline pt-3 text-sm">
        {s.news.map((n) => (
          <li key={n.link} className="break-words">
            <a href={n.link} target="_blank" rel="noopener noreferrer" className="hover:text-accent">{n.title}</a>
            <span className="ml-2 font-mono text-xs text-muted">{day(n.published)}</span>
          </li>
        ))}
        {s.news.length === 0 && <li className="text-ink-2">{s.failed.includes("新聞") ? "新聞暫時抓不到。" : "最近 7 天沒有標題提到這家公司的新聞。"}</li>}
      </ul>
    </li>
  );
}

/** 觀察名單：美股半導體 / 雲端公司的最新一季財報與新聞 */
export default function Watchlist() {
  const [stocks, setStocks] = useState<WatchStock[] | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    fetch("/api/watchlist")
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then((d) => setStocks(d.stocks))
      .catch(() => setFailed(true));
  }, []);

  return (
    <section>
      <h2 className="text-2xl font-bold">半導體觀察名單</h2>
      <p className="mt-1 text-sm text-ink-2">最新一季財報和最近 7 天的新聞，資料來自 Yahoo Finance，每 6 小時更新。</p>
      {failed && <p className="glass mt-4 rounded-2xl p-5 text-sm">觀察名單暫時抓不到，重新整理頁面再試一次。</p>}
      {!failed && !stocks && <div className="glass mt-4 h-40 animate-pulse rounded-2xl" aria-label="讀取觀察名單" />}
      {stocks && (
        <ul className="mt-4 grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {stocks.map((s) => <Stock key={s.ticker} s={s} />)}
        </ul>
      )}
    </section>
  );
}
