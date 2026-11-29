"use client";

import { useState } from "react";

import { type Outlook, saveOutlookRefs } from "@/lib/outlook";
import { type Access, buttonCls, postTool } from "./shared";

const DOMINO_COLOR: Record<string, string> = { 已發生: "bg-alert/80", 已啟動: "bg-warn/80", 觀察中: "bg-accent/40", 未發生: "bg-hairline" };

/** 年度展望：券商與研究機構報告的整理（要密碼；內容不在公開倉庫）。只用來看懂市場，不是買賣建議 */
export default function OutlookTool({ access }: { access: Access }) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [o, setO] = useState<Outlook | null>(null);

  async function run() {
    if (!access.passcode.trim()) return setError("請先輸入上方的使用密碼。");
    setLoading(true);
    setError(null);
    const [body, err] = await postTool<Outlook>("/api/outlook", { passcode: access.passcode });
    setLoading(false);
    if (err || !body) return setError(err);
    access.remember();
    setO(body);
    saveOutlookRefs(body.thresholds);
  }

  return (
    <div className="space-y-4">
      <p className="text-xs text-muted">
        把各家年度展望報告整理成：共識與分歧、三種情境、骨牌倒到哪、接下來盯什麼。解鎖後，報告的判讀門檻也會畫在下方對應的指標卡片上。
        <b className="text-ink-2">這是「看懂新聞的地圖」，不是買賣的扳機。</b>
      </p>
      <button onClick={run} disabled={loading} className={buttonCls}>{loading ? "讀取中…" : "打開 2027 展望"}</button>
      {error && <p className="rounded-lg bg-alert/10 px-3 py-2 text-sm text-alert">{error}</p>}

      {o && !loading && (
        <div className="space-y-5 text-sm text-ink-2">
          <p className="text-[11px] text-muted">資料到 {o.asof}，有效期限 {o.expires}。{o.sources}</p>
          {o.warning && <p className="rounded-lg bg-alert/10 px-3 py-2 text-alert">⚠️ {o.warning}</p>}
          <p className="text-base font-semibold text-ink">{o.headline}</p>

          <div>
            <h3 className="mb-2 font-semibold text-ink">📅 接下來盯什麼{o.nextEvent && <span className="ml-2 text-xs text-accent">下一件：{o.nextEvent.date} {o.nextEvent.label}</span>}</h3>
            <ol className="relative space-y-1.5 border-l border-hairline pl-4">
              {o.events.map((e) => (
                <li key={e.date + e.label} className={e.past ? "text-muted line-through decoration-hairline" : ""}>
                  <span className={`absolute -left-[5px] mt-1.5 h-2.5 w-2.5 rounded-full ${e.past ? "bg-hairline" : "bg-accent"}`} />
                  <span className="font-mono text-xs">{e.date}</span> <b className={e.past ? "" : "text-ink"}>{e.label}</b>：{e.why}
                </li>
              ))}
            </ol>
            <p className="mt-1 text-[11px] text-muted">{o.eventNote}</p>
          </div>

          <div>
            <h3 className="mb-2 font-semibold text-ink">🧱 壞情境的骨牌倒到哪</h3>
            <div className="flex flex-wrap items-end gap-1.5">
              {o.dominoes.map((d, i) => (
                <div key={d.step} className="w-[7.5rem] text-center">
                  <div className={`mx-auto mb-1 h-14 w-5 origin-bottom rounded-sm ${DOMINO_COLOR[d.status] ?? "bg-hairline"} ${d.status === "已發生" ? "rotate-[24deg]" : d.status === "已啟動" ? "rotate-[10deg]" : ""}`} />
                  <p className="text-xs font-semibold text-ink">{i + 1}. {d.step}</p>
                  <p className="text-[11px]">{d.status}{d.note && `：${d.note}`}</p>
                </div>
              ))}
            </div>
            <p className="mt-1 text-[11px] text-muted">{o.dominoNote}</p>
          </div>

          <div>
            <h3 className="mb-2 font-semibold text-ink">🎲 三種情境</h3>
            <div className="flex h-7 overflow-hidden rounded-md text-[11px] font-semibold text-page">
              {o.scenarios.map((s, i) => (
                <div key={s.name} style={{ width: `${s.prob}%` }} className={`flex items-center justify-center ${["bg-accent", "bg-alert/80", "bg-up/80"][i % 3]}`}>{s.name} {s.prob}%</div>
              ))}
            </div>
            <ul className="mt-2 space-y-1">{o.scenarios.map((s) => <li key={s.name}><b className="text-ink">{s.name}</b>：{s.desc}</li>)}</ul>
            <p className="mt-1 text-[11px] text-muted">{o.scenarioNote}</p>
          </div>

          <div>
            <h3 className="mb-2 font-semibold text-ink">📏 報告的判讀門檻 vs 現在</h3>
            <ul className="space-y-1">
              {o.thresholds.map((t) => (
                <li key={t.card}>
                  <span className={`mr-1.5 inline-block h-2 w-2 rounded-full ${t.hit == null ? "bg-hairline" : t.hit ? "bg-warn" : "bg-accent"}`} />
                  <b className="text-ink">{t.label}</b>：{t.status}。<span className="text-muted">{t.meaning}</span>
                </li>
              ))}
            </ul>
          </div>

          <div>
            <h3 className="mb-2 font-semibold text-ink">🤝 共識</h3>
            <ol className="list-decimal space-y-0.5 pl-5">{o.consensus.map((c) => <li key={c}>{c}</li>)}</ol>
          </div>

          <div>
            <h3 className="mb-2 font-semibold text-ink">⚖️ 分歧</h3>
            <div className="grid gap-2 sm:grid-cols-2">
              {o.divergence.map((d) => (
                <div key={d.topic} className="rounded-lg border border-hairline bg-page/60 px-3 py-2">
                  <p className="font-semibold text-ink">{d.topic}</p>
                  <p className="mt-1 text-xs"><span className="text-up">樂觀：</span>{d.bull}</p>
                  <p className="text-xs"><span className="text-alert">謹慎：</span>{d.bear}</p>
                </div>
              ))}
            </div>
          </div>

          <div>
            <h3 className="mb-2 font-semibold text-ink">🏭 產業展望</h3>
            <div className="grid gap-2 sm:grid-cols-2">
              {o.industry.map((g) => (
                <div key={g.title} className="rounded-lg border border-hairline bg-page/60 px-3 py-2">
                  <p className="font-semibold text-ink">{g.title}</p>
                  <ul className="mt-1 list-disc space-y-0.5 pl-4 text-xs">{g.points.map((p) => <li key={p}>{p}</li>)}</ul>
                </div>
              ))}
            </div>
          </div>
          <p className="text-[11px] text-muted">各家預測〔非承諾〕；不含個股建議。</p>
        </div>
      )}
    </div>
  );
}
