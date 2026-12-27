import type { Accuracy, FactorHealth } from "@/lib/types";

const GROUP_BREAKS = [45, 55];   // 與 holly/accuracy.py 的 GROUPS 一致
const STATES: { key: FactorHealth["state"]; label: string }[] = [
  { key: "works", label: "還靈，可以看" },
  { key: "weak", label: "變弱，參考就好" },
  { key: "reversed", label: "最近方向相反，先別看" },
];

function Factors({ title, items }: { title: string; items: FactorHealth[] }) {
  return (
    <div>
      <h4 className="text-sm font-semibold">{title}</h4>
      <dl className="mt-2 space-y-2 text-sm">
        {STATES.map(({ key, label }) => {
          const names = items.filter((f) => f.state === key).map((f) => f.label);
          return names.length > 0 && (
            <div key={key}>
              <dt className="text-xs text-muted">{label}</dt>
              <dd className={key === "works" ? "text-ink" : "text-ink-2"}>{names.join("、")}</dd>
            </div>
          );
        })}
      </dl>
    </div>
  );
}

/** 預測成績單：過去的預測對答案，告訴讀者現在先看哪裡 */
export default function AccuracyPanel({ accuracy, today }: { accuracy: Accuracy; today: number }) {
  const { market, guide, factors } = accuracy;
  const current = today < GROUP_BREAKS[0] ? 0 : today < GROUP_BREAKS[1] ? 1 : 2;
  return (
    <section>
      <h2 className="text-2xl font-bold">現在先看哪裡</h2>
      <p className="mt-1 text-sm text-ink-2">每次更新數據，都把過去的預測拿來對答案。準的先看，不準的先別看。</p>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <div className="glass rounded-2xl p-5">
          <ul className="space-y-4">
            {guide.map((g) => (
              <li key={g.title} className="flex gap-3">
                <span className={`mt-0.5 h-fit shrink-0 rounded-md px-2 py-0.5 text-xs font-semibold ${g.level === "use" ? "bg-accent text-page" : "bg-neutral text-ink-2"}`}>
                  {g.level === "use" ? "先看" : "先別看"}
                </span>
                <div>
                  <p className="text-sm font-semibold">{g.title}</p>
                  <p className="mt-0.5 text-sm text-ink-2">{g.text}</p>
                </div>
              </li>
            ))}
          </ul>
        </div>

        <div className="glass rounded-2xl p-5">
          <h3 className="font-semibold">預測之後，台股 3 個月後真的上漲的比例</h3>
          <ul className="mt-3 space-y-3">
            {market.groups.map((g, i) => (
              <li key={g.label}>
                <div className="flex items-baseline justify-between gap-2 text-sm">
                  <span className={i === current ? "font-semibold text-ink" : "text-ink-2"}>{g.label}{i === current && `，今天 ${today}`}</span>
                  <span className="font-mono text-ink">{g.upRate == null ? "還沒有紀錄" : `${g.upRate}%`}</span>
                </div>
                <div className="mt-1 h-2 rounded-full bg-neutral">
                  <div className="h-full rounded-full" style={{ width: `${g.upRate ?? 0}%`, background: i === current ? "var(--accent)" : "var(--muted)" }} />
                </div>
                {g.avgReturn != null && <p className="mt-1 text-xs text-muted">平均報酬 {g.avgReturn > 0 ? "+" : ""}{g.avgReturn}%，{g.weeks} 週</p>}
              </li>
            ))}
          </ul>
          <p className="mt-3 text-xs leading-relaxed text-muted">
            從 {market.from.slice(0, 7)} 起每週預測一次，不分高低分的上漲比例是 {market.upRate}%。互不重疊的只有約 {market.independent} 段，
            而且指標是看過歷史才挑的，所以實際會比這裡差一些。
          </p>
        </div>

        <div className="glass rounded-2xl p-5 lg:col-span-2">
          <h3 className="font-semibold">最近 2 年，哪些指標還靈</h3>
          <div className="mt-3 grid gap-5 sm:grid-cols-2">
            <Factors title="看 3 個月後漲跌" items={factors.opportunity} />
            <Factors title="看 1 個月內震盪" items={factors.risk} />
          </div>
        </div>
      </div>
    </section>
  );
}
