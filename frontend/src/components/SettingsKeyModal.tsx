import { SlidersHorizontal, X } from "lucide-react";
import { useEffect, useState } from "react";
import {
  AuthRequiredError,
  fetchPortfolioConfig,
  updatePortfolioConfig,
} from "../api/client";
import type { AccountType } from "../types/api";

interface SettingsKeyModalProps {
  open: boolean;
  onClose: () => void;
  onSaved: () => void;
  onRequireLogin: () => void;
}

export function SettingsKeyModal({
  open,
  onClose,
  onSaved,
  onRequireLogin,
}: SettingsKeyModalProps) {
  const [configAccount, setConfigAccount] = useState<AccountType>("auto");
  const [capital, setCapital] = useState("500000");
  const [maxSlots, setMaxSlots] = useState("10");
  const [targetPct, setTargetPct] = useState("20");
  const [slPct, setSlPct] = useState("10");
  const [minBreadth, setMinBreadth] = useState("40");
  const [minTurnover, setMinTurnover] = useState("5");
  const [autoTradeEnabled, setAutoTradeEnabled] = useState(true);
  const [maxBuysPerDay, setMaxBuysPerDay] = useState("3");
  const [maxGapUpPct, setMaxGapUpPct] = useState("2");
  const [savingConfig, setSavingConfig] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setMsg(null);
    setErr(null);
    void fetchPortfolioConfig(configAccount)
      .then((cfg) => {
        setCapital(String(cfg.initial_capital));
        setMaxSlots(String(cfg.max_slots));
        setTargetPct(String(cfg.target_pct));
        setSlPct(String(cfg.sl_pct));
        setMinBreadth(String(cfg.min_breadth_pct));
        setMinTurnover(String(cfg.min_turnover_cr));
        setAutoTradeEnabled(Boolean(cfg.auto_trade_enabled));
        setMaxBuysPerDay(String(cfg.max_buys_per_day));
        setMaxGapUpPct(String(cfg.max_gap_up_pct));
      })
      .catch(() => {
        // ignore if offline
      });
  }, [open, configAccount]);

  if (!open) return null;

  const handleSaveConfig = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingConfig(true);
    setMsg(null);
    setErr(null);
    try {
      await updatePortfolioConfig(
        {
          initial_capital: Number(capital),
          max_slots: Number(maxSlots),
          target_pct: Number(targetPct),
          sl_pct: Number(slPct),
          min_breadth_pct: Number(minBreadth),
          min_turnover_cr: Number(minTurnover),
          auto_trade_enabled: configAccount === "auto" ? autoTradeEnabled : false,
          max_buys_per_day: Number(maxBuysPerDay),
          max_gap_up_pct: Number(maxGapUpPct),
        },
        configAccount
      );
      onSaved();
      setMsg(
        `${configAccount === "manual" ? "Kiran's Portfolio" : "Auto Bot"} rules updated.`
      );
    } catch (error) {
      if (error instanceof AuthRequiredError) {
        onRequireLogin();
      }
      setErr(error instanceof Error ? error.message : "Failed to update config");
    } finally {
      setSavingConfig(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
      <div className="w-full max-w-lg rounded-2xl border border-orange-500/40 bg-white p-6 shadow-2xl dark:bg-obsidian-900">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <SlidersHorizontal className="h-5 w-5 text-orange-500" />
            <h3 className="text-base font-bold text-zinc-900 dark:text-white">
              Portfolio Rules &amp; Sizing
            </h3>
          </div>
          <button
            onClick={onClose}
            className="rounded-lg p-1 text-zinc-500 hover:bg-zinc-100 dark:hover:bg-zinc-800"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {msg && <div className="mt-3 rounded-xl bg-emerald-500/15 px-3 py-2 text-xs text-emerald-500">{msg}</div>}
        {err && <div className="mt-3 rounded-xl bg-rose-500/15 px-3 py-2 text-xs text-rose-500">{err}</div>}

        <form onSubmit={handleSaveConfig} className="mt-4 space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-zinc-600 dark:text-zinc-300">
              Configure Rules For
            </span>
            <div className="inline-flex rounded-lg border border-zinc-300 p-0.5 dark:border-zinc-700">
              {(
                [
                  ["auto", "Auto Bot"],
                  ["manual", "Kiran's Portfolio"],
                ] as const
              ).map(([acc, lbl]) => (
                <button
                  key={acc}
                  type="button"
                  onClick={() => setConfigAccount(acc)}
                  className={`rounded-md px-2.5 py-1 text-xs font-semibold ${
                    configAccount === acc
                      ? "bg-orange-500 text-black"
                      : "text-zinc-500 hover:text-zinc-900 dark:hover:text-white"
                  }`}
                >
                  {lbl}
                </button>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-xs font-semibold text-zinc-600 dark:text-zinc-400">Initial Capital (₹)</label>
              <input
                type="number"
                min="1000"
                step="1000"
                value={capital}
                onChange={(e) => setCapital(e.target.value)}
                className="mt-1 w-full rounded-xl border border-zinc-300 bg-zinc-50 px-3 py-2 text-sm dark:border-zinc-700 dark:bg-obsidian-950 dark:text-white"
              />
            </div>
            <div>
              <label className="text-xs font-semibold text-zinc-600 dark:text-zinc-400">Max Slots</label>
              <input
                type="number"
                min="1"
                max="50"
                value={maxSlots}
                onChange={(e) => setMaxSlots(e.target.value)}
                className="mt-1 w-full rounded-xl border border-zinc-300 bg-zinc-50 px-3 py-2 text-sm dark:border-zinc-700 dark:bg-obsidian-950 dark:text-white"
              />
            </div>
            <div>
              <label className="text-xs font-semibold text-zinc-600 dark:text-zinc-400">Target %</label>
              <input
                type="number"
                min="1"
                step="0.5"
                value={targetPct}
                onChange={(e) => setTargetPct(e.target.value)}
                className="mt-1 w-full rounded-xl border border-zinc-300 bg-zinc-50 px-3 py-2 text-sm dark:border-zinc-700 dark:bg-obsidian-950 dark:text-white"
              />
            </div>
            <div>
              <label className="text-xs font-semibold text-zinc-600 dark:text-zinc-400">Stoploss %</label>
              <input
                type="number"
                min="1"
                max="99"
                step="0.5"
                value={slPct}
                onChange={(e) => setSlPct(e.target.value)}
                className="mt-1 w-full rounded-xl border border-zinc-300 bg-zinc-50 px-3 py-2 text-sm dark:border-zinc-700 dark:bg-obsidian-950 dark:text-white"
              />
            </div>
            <div>
              <label className="text-xs font-semibold text-zinc-600 dark:text-zinc-400">Min Breadth % (&gt;50-SMA)</label>
              <input
                type="number"
                min="0"
                max="100"
                step="1"
                value={minBreadth}
                onChange={(e) => setMinBreadth(e.target.value)}
                className="mt-1 w-full rounded-xl border border-zinc-300 bg-zinc-50 px-3 py-2 text-sm dark:border-zinc-700 dark:bg-obsidian-950 dark:text-white"
              />
            </div>
            <div>
              <label className="text-xs font-semibold text-zinc-600 dark:text-zinc-400">Min Turnover (₹ Cr)</label>
              <input
                type="number"
                min="0"
                step="0.5"
                value={minTurnover}
                onChange={(e) => setMinTurnover(e.target.value)}
                className="mt-1 w-full rounded-xl border border-zinc-300 bg-zinc-50 px-3 py-2 text-sm dark:border-zinc-700 dark:bg-obsidian-950 dark:text-white"
              />
            </div>
            {configAccount === "auto" && (
              <>
                <div>
                  <label className="text-xs font-semibold text-zinc-600 dark:text-zinc-400">Max Buys / Day (9:25 AM)</label>
                  <input
                    type="number"
                    min="1"
                    max="20"
                    value={maxBuysPerDay}
                    onChange={(e) => setMaxBuysPerDay(e.target.value)}
                    className="mt-1 w-full rounded-xl border border-zinc-300 bg-zinc-50 px-3 py-2 text-sm dark:border-zinc-700 dark:bg-obsidian-950 dark:text-white"
                  />
                </div>
                <div>
                  <label className="text-xs font-semibold text-zinc-600 dark:text-zinc-400">Max Morning Gap Up %</label>
                  <input
                    type="number"
                    min="0"
                    max="50"
                    step="0.25"
                    value={maxGapUpPct}
                    onChange={(e) => setMaxGapUpPct(e.target.value)}
                    className="mt-1 w-full rounded-xl border border-zinc-300 bg-zinc-50 px-3 py-2 text-sm dark:border-zinc-700 dark:bg-obsidian-950 dark:text-white"
                  />
                </div>
              </>
            )}
          </div>

          {configAccount === "auto" && (
            <label className="flex items-center gap-2 text-xs font-medium text-zinc-700 dark:text-zinc-300">
              <input
                type="checkbox"
                checked={autoTradeEnabled}
                onChange={(e) => setAutoTradeEnabled(e.target.checked)}
                className="rounded border-zinc-600 accent-orange-500"
              />
              Enable Automated 9:25 AM IST Paper Buys (Max {maxBuysPerDay}/day, Gap &le; +{maxGapUpPct}%)
            </label>
          )}

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-xl border border-zinc-300 px-4 py-2 text-sm font-medium text-zinc-700 hover:bg-zinc-100 dark:border-zinc-700 dark:text-zinc-300 dark:hover:bg-zinc-800"
            >
              Close
            </button>
            <button
              type="submit"
              disabled={savingConfig}
              className="rounded-xl bg-orange-500 px-4 py-2 text-sm font-semibold text-black hover:bg-orange-400 disabled:opacity-60"
            >
              {savingConfig ? "Updating..." : "Save Rules"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
