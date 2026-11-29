// 年度展望（要密碼）：型別，以及「解鎖後把報告門檻線加到指標卡片上」的共用狀態
import { useSyncExternalStore } from "react";

export interface OutlookThreshold {
  card: string;
  value: number;
  label: string;
  direction: "above" | "below";
  meaning: string;
  hit: boolean | null;
  status: string;
}

export interface Outlook {
  title: string;
  asof: string;
  expires: string;
  expired: boolean;
  warning: string | null;
  sources: string;
  headline: string;
  consensus: string[];
  divergence: { topic: string; bull: string; bear: string }[];
  scenarios: { name: string; prob: number; desc: string }[];
  scenarioNote: string;
  dominoes: { step: string; status: string; note: string }[];
  dominoNote: string;
  events: { date: string; label: string; why: string; past: boolean }[];
  eventNote: string;
  nextEvent: { date: string; label: string } | null;
  industry: { title: string; points: string[] }[];
  thresholds: OutlookThreshold[];
}

// 解鎖後的門檻線只存在這個分頁 (sessionStorage)，關掉分頁就消失；不進公開頁面的初始內容
const KEY = "holly-outlook-refs";
const EVENT = "holly-outlook-refs";
export type OutlookRef = { value: number; label: string; outlook: true };
type Refs = Record<string, OutlookRef[]>;
let cache: { raw: string | null; refs: Refs } = { raw: null, refs: {} };

function read(): Refs {
  let raw: string | null = null;
  try {
    raw = sessionStorage.getItem(KEY);
  } catch {}
  if (raw !== cache.raw) cache = { raw, refs: raw ? (JSON.parse(raw) as Refs) : {} };
  return cache.refs;
}

const EMPTY: Refs = {};
function subscribe(cb: () => void) {
  window.addEventListener(EVENT, cb);
  return () => window.removeEventListener(EVENT, cb);
}

export function saveOutlookRefs(thresholds: OutlookThreshold[]) {
  const refs: Refs = {};
  for (const t of thresholds) (refs[t.card] ??= []).push({ value: t.value, label: `展望：${t.label}`, outlook: true });
  try {
    sessionStorage.setItem(KEY, JSON.stringify(refs));
  } catch {}
  window.dispatchEvent(new Event(EVENT));
}

/** 某張卡片要多畫的「報告門檻線」(沒解鎖時是空的) */
export function useOutlookRefs(cardId: string) {
  const refs = useSyncExternalStore(subscribe, read, () => EMPTY);
  return refs[cardId] ?? [];
}
