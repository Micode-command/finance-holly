// 與 api/payload.py 的輸出一一對應

export type CardDesc =
  | { kind: "explain"; formula: string; threshold: string; impact: string; thresholdLabel: string }
  | { kind: "tip"; summary: string; hint: string };

export type Range = "3M" | "1Y" | "3Y";

export interface Card {
  id: string;
  title: string;
  desc: CardDesc;
  prType: "C" | "G";
  isMacro: boolean;
  invertColor: boolean;
  decimals: number;
  signed: boolean;
  prefix: string;
  suffix: string;
  changeMode: "pct" | "abs";
  defaultRange: Range;
  prNeutral: boolean;
  refLines: { value: number; label: string }[];
  terms: string[];
  available: boolean;
  latest?: number;
  lastDate?: string;
  changes?: { label: string; value: number | null }[];
  percentiles?: { label: string; value: number | null }[];
  note?: string | null;
  series?: [string, number, number | null][]; // [日期, 數值, 均線]
  maLabel?: string | null;
}

export interface Section {
  title: string;
  nav: string;
  intro: string;
  cards: Card[];
}

export type Stance = "offensive" | "neutral" | "defensive";

export interface Verdict {
  stance: Stance;
  label: string;
  headline: string;
  actions: string[];
  drivers: { tone: "good" | "bad"; text: string; short: string }[];
  one_liner: string;
}

export interface Vital {
  id: string;
  label: string;
  value: number;
  change: number;
  changeMode: "pct" | "abs";
  prefix: string;
  suffix: string;
  decimals: number;
  invertColor: boolean;
  date: string;
}

export interface NewsItem {
  title: string;
  link: string;
  published: string | null;
  source: string;
  region?: "台灣" | "國際" | "美國" | "日本";
  topics: string[];
  related: { id: string; label: string }[];
}

export interface MacroNote {
  topic: string;
  tone: "good" | "bad" | "neutral";
  zh: string;
  en: string;
  metric: { label: string; value: string; change: string | null };
}

export interface Regime {
  Forecast_Prob_Low_Vol: number;
  Forecast_Prob_High_Vol: number;
  Forecast_Prob_Black_Swan: number;
}

export interface ScoreFactor {
  key: string;
  label: string;
  value: string;
  score: number; // 0~100，越高 = 對該分數貢獻越大
  why: string;
}

export interface MarketScores {
  opportunity: number;
  risk: number;
  opportunity_change_5d: number;
  risk_change_5d: number;
  opportunity_details: ScoreFactor[];
  risk_details: ScoreFactor[];
  odds: { range: string; upProb: number; avgReturn: number; days: number; baseUpProb: number } | null;
  history: [string, number, number][];
  projection?: { opportunity: [number, number, number, number][]; risk: [number, number, number, number][] }; // [交易日數, 中, 低, 高]
}

export interface PathAccuracy { model: number; stay: number; mean: number; coverage: number; weeks: number; independent: number }

export interface FactorHealth { key: string; label: string; full: number; recent: number; state: "works" | "weak" | "reversed" }

/** holly/accuracy.py 的 scorecard() */
export interface Accuracy {
  market: {
    model: number; mean: number; upRate: number; from: string; weeks: number; independent: number;
    groups: { label: string; weeks: number; upRate: number | null; avgReturn: number | null }[];
  };
  paths: Record<"opportunity" | "risk", PathAccuracy>;
  shortPaths: Record<"opportunity" | "risk", PathAccuracy>;
  factors: Record<"opportunity" | "risk", FactorHealth[]>;
  guide: { level: "use" | "skip"; title: string; text: string }[];
}

/** holly/opening_log.py 的 summary() */
export interface LiveRecord { days: number; from: string; hitRate: number; inBand: number }

/** holly/watchlist.py */
export interface WatchStock {
  ticker: string;
  name: string;
  quarter: { quarterEnd: string; revenueYoY: number | null; grossMargin: number | null; grossMarginYearAgo: number | null } | null;
  nextEarnings: string | null;
  news: { title: string; link: string; published: string }[];
  failed: string[];
}

export interface BottomFishing {
  values: Record<"Brent" | "CPI_YoY" | "DGS10" | "DGS30" | "DGS2" | "IORB", number>;
  oilOk: boolean;
  cpiOk: boolean;
  longRatesOk: boolean;
  cutPricedIn: boolean;
  met: number;
}

export interface Dashboard {
  asOf: string;
  missingFred: string[];
  missingTw: string[];
  stale: { id: string; label: string; lastDate: string; days: number }[];
  aiEnabled: boolean;
  verdict: Verdict;
  vitals: Vital[];
  regime: Regime;
  volatilityHeat: number | null;
  news: NewsItem[];
  macro: MacroNote[];
  scores: MarketScores | null;
  accuracy: Accuracy | null;
  bottomFishing: BottomFishing | null;
  sections: Section[];
}

export interface NewsImpact {
  event: string;
  sources: number[];
  short_term: string;
  long_term: string;
  affected: { asset: string; direction: "up" | "down" | "mixed"; range: string }[];
  priced_in: string;
  allocation: string;
  invalidation: string;
}

export interface AiResult {
  error?: string;
  model?: string;
  cached?: boolean;
  generatedAt?: string;
  phase?: string;
  liquidity?: string;
  news_impacts?: NewsImpact[];
  playbook?: string;
  tech_hotspots?: string;
  allocation?: Record<string, number>;
  allocation_reasons?: Record<string, string>;
  sources?: { title: string; link: string | null }[];
}

export interface MarketStatus {
  state: "pre_open" | "open" | "closed" | "holiday" | "weekend" | "suspended";
  label: string;
  detail: string;
  reason: string | null;
  note?: string;
  lastClosedDay: string;
  nextOpenDay: string;
  hoursToOpen: number;
}

export interface OpenForecast {
  lastClose: number | null;
  lastClosedDay: string;
  inputs: { key: string; label: string; pct: number | null; detail: string | null }[];
  model: "full" | "night_only" | "us_only" | null;
  message?: string;
  modelLabel?: string;
  gapPct?: number;
  gapPoints?: number | null;
  low?: number;
  high?: number;
  direction?: string;
  hitRate?: number;
  band?: number;
}

export interface StockBrief {
  id: string;
  name: string;
  industry: string;
}

export interface Zone { low: number; high: number; touches: number }

export interface TradePlan {
  entryLow: number; entryHigh: number; entry: number; stop: number; target: number; targetBasis: string;
  rr: number | null; grade: "佳" | "普通" | "不划算" | null; upside: number; downside: number;
}

export interface Technicals {
  close?: number;
  date?: string;
  mas: { days: number; name: string; value: number; above: boolean; rising: boolean }[];
  momentum: { rsi: number; rsiPrev: number; k: number; d: number; kPrev: number; dPrev: number; macdHist: number; macdHistPrev: number; dif: number };
  trend: { kind: "上升" | "下降" | "盤整"; monthlyPct: number; r2: number; days: number; start: [string, number]; end: [string, number]; channel: [number, number] } | null;
  atr?: number;
  supports: Zone[];
  resistances: Zone[];
  plan: TradePlan;
  readings: string[];
  chart?: (string | number | null)[][]; // [日期, 收盤, 各均線...]
  chartMas?: number[];
}

export interface StockCheck {
  status: "ok";
  stock: StockBrief;
  cached: boolean;
  model: string | null;
  generatedAt: string;
  error?: string;
  market: { label: string; headline: string; opportunity: number; risk: number };
  metrics: {
    price: { close: number; date: string; ret1m: number | null; ret3m: number | null; ret1y: number | null; high52: number; low52: number;
      ma200dev: number | null; vol: number; band68: [number, number]; band90: [number, number]; beta: number | null } | null;
    revenue: { month: string; latest: number; yoy: number | null; mom: number | null; yoy3m: number | null; ytdYoy: number | null } | null;
    income: { quarter: string; grossMargin: number | null; grossMarginYearAgo: number | null; opMargin: number | null; opMarginYearAgo: number | null;
      epsLatest: number | null; epsTTM: number | null; epsTTMPrev: number | null; quarterRevenueYoy: number | null } | null;
    balance: { debtRatio: number | null; currentRatio: number | null; cash: number | null } | null;
    valuation: { pe: number | null; pePercentile: number | null; pb: number; dividendYield: number } | null;
    flows: { foreign20d: number; trust20d: number; days: number } | null;
    technicals: Technicals | null;
  };
  ai: {
    summary: string; stance: string; price_3m: { bear: number; base: number; bull: number } | null;
    reasoning: string; strengths: string[]; risks: string[]; catalysts: string[]; valuation: string; for_long_term_holder: string; outsideBand: boolean;
    technical_view?: string; trade_case?: string; invalidation?: string;
  } | null;
}

export interface PortfolioHolding {
  id: string; name: string; industry: string; weight: number; isEtf: boolean; isBond: boolean;
  ret3m: number | null; ret1y: number | null; vol: number | null; beta: number | null; ma200dev: number | null;
  pe: number | null; dividendYield: number | null;
}

export interface PortfolioCheck {
  status: "ok";
  holdings: PortfolioHolding[];
  cash: number;
  goal: string;
  model: string | null;
  error?: string;
  market: { label: string; headline: string; opportunity: number; risk: number };
  metrics: {
    equity: number; cash: number; stockLike: number; bond: number; etfWeight: number;
    topHolding: { name: string; weight: number }; effectiveN: number; beta: number | null; avgVol: number | null;
    dividendYield: number | null; industries: Record<string, number>;
  };
  ai: {
    summary: string; risk_level: string; fit_with_market: string; strengths?: string[]; issues: string[];
    suggestions: { action: string; target: string; detail: string }[];
    suggested_weights: { name: string; current: number; suggested: number }[];
    next_steps: string[];
    stanceCheck: { change: number; allowed: [number, number]; ok: boolean } | null;
  } | null;
}

export interface RadarStock {
  code: string; name: string; industry: string | null; note: string | null; inorganic: boolean;
  close: number; pe: number | null; normalPE: number | null; fairPrice: number | null; fairGap: number | null;
  yoy3: number | null; latestYoy: number | null; accel: number | null; dividendYield: number | null;
  theme: string | null; indirectTheme: string | null; business: string | null; why: string | null;
  technicals: Technicals | null; case: string | null; invalidation: string | null;
}

export interface RadarResult {
  status: "ok";
  cached: boolean;
  generatedAt: string;
  revenueMonth: string;
  priceDate: string | null;
  model: string | null;
  error?: string;
  funnel: { universe: number; revHigh: number; accel: number; passed: number };
  backtest: { period: string; upProb: number; baseUpProb: number; beatMedian: number; avgReturn: number; medianReturn: number;
    baseAvgReturn: number; portfolioBeatMarket: number; picksPerMonth: number };
  themes: { name: string; demand: string; watch: string }[];
  stocks: RadarStock[];
}
