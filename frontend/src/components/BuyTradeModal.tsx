import { TrendingUp, X } from "lucide-react";
import { useEffect, useState } from "react";
import { AuthRequiredError, buyPaperTrade } from "../api/client";
import type { BuySignal, TradeAccountType } from "../types/api";

interface BuyTradeModalProps {
  open: boolean;
  account?: TradeAccountType;
  allowAccountSelect?: boolean;
  prefillSignal: BuySignal | null;
  defaultDate: string;
  slotAllocation: number;
  targetPct: number;
  slPct: number;
  exitMode?: "fixed" | "trailing_sl";
  onClose: () => void;
  onSuccess: () => void;
  onRequireKey: () => void;
}

export function BuyTradeModal({
  open,
  account = "manual",
  allowAccountSelect = false,
  prefillSignal,
  defaultDate,
  slotAllocation,
  targetPct,
  slPct,
  exitMode = "fixed",
  onClose,
  onSuccess,
  onRequireKey,
}: BuyTradeModalProps) {
  const [targetAccount, setTargetAccount] = useState<TradeAccountType>(account);
  const [symbol, setSymbol] = useState("");
  const [companyName, setCompanyName] = useState("");
  const [entryDate, setEntryDate] = useState(defaultDate);
  const [entryPrice, setEntryPrice] = useState("");
  const [qty, setQty] = useState("");
  const [notes, setNotes] = useState("");
  const [allowOverride, setAllowOverride] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setError(null);
    setAllowOverride(false);
    setTargetAccount(account);
    if (prefillSignal) {
      setSymbol(prefillSignal.symbol);
      setCompanyName(prefillSignal.company_name);
      setEntryDate(defaultDate);
      setEntryPrice(String(prefillSignal.entry_price));
      const calcQty =
        prefillSignal.suggested_qty > 0
          ? prefillSignal.suggested_qty
          : Math.max(1, Math.floor(slotAllocation / prefillSignal.entry_price));
      setQty(String(calcQty));
      setNotes(`Rank #${prefillSignal.rank} | 6M Mom +${prefillSignal.mom_6m_pct.toFixed(2)}%`);
    } else {
      setSymbol("");
      setCompanyName("");
      setEntryDate(defaultDate);
      setEntryPrice("");
      setQty("");
      setNotes("");
    }
  }, [open, account, prefillSignal, defaultDate, slotAllocation]);

  if (!open) return null;

  const isTrailing = targetAccount === "momentum" || (targetAccount === account && exitMode === "trailing_sl");
  const effSlPct = targetAccount === "momentum" ? 20 : slPct;
  const pxNum = Number(entryPrice) || 0;
  const qtyNum = Number(qty) || 0;
  const invested = pxNum * qtyNum;
  const targetPx = pxNum * (1 + targetPct / 100);
  const slPx = pxNum * (1 - effSlPct / 100);

  const accountLabel =
    targetAccount === "momentum"
      ? "Weekly Momentum Bot ₹5L (20% Trail SL)"
      : targetAccount === "auto"
      ? "Inside Bar Bot ₹5L (+20% / -10%)"
      : "Kiran's Portfolio (Manual)";

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      await buyPaperTrade({
        account: targetAccount,
        symbol: symbol.trim().toUpperCase(),
        company_name: companyName.trim(),
        entry_date: entryDate,
        entry_price: Number(entryPrice),
        qty: Math.trunc(Number(qty)),
        scan_signal_id: prefillSignal?.id ?? null,
        mom_6m_pct: prefillSignal?.mom_6m_pct ?? null,
        setup_date: prefillSignal?.setup_date ?? null,
        notes,
        allow_regime_override: allowOverride,
      });
      onSuccess();
      onClose();
    } catch (err) {
      if (err instanceof AuthRequiredError) {
        onRequireKey();
      }
      setError(err instanceof Error ? err.message : "Failed to submit paper trade");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
      <div className="w-full max-w-lg rounded-2xl border border-orange-500/40 bg-white p-6 shadow-2xl dark:bg-obsidian-900">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <TrendingUp className="h-5 w-5 text-orange-500" />
            <div>
              <h3 className="text-base font-bold text-zinc-900 dark:text-white">
                {prefillSignal ? `Paper Buy: ${prefillSignal.symbol}` : "Log Paper Buy Trade"}
              </h3>
              <p className="text-[11px] font-medium text-orange-500">
                Target: {accountLabel}
              </p>
            </div>
          </div>
          <button onClick={onClose} className="rounded-lg p-1 text-zinc-500 hover:bg-zinc-100 dark:hover:bg-zinc-800">
            <X className="h-4 w-4" />
          </button>
        </div>

        {error && (
          <div className="mt-3 rounded-xl border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-500">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="mt-4 space-y-3.5">
          {allowAccountSelect && (
            <div>
              <label className="text-xs font-semibold text-zinc-600 dark:text-zinc-400">
                Target Paper Portfolio
              </label>
              <select
                value={targetAccount}
                onChange={(e) => setTargetAccount(e.target.value as TradeAccountType)}
                className="mt-1 w-full rounded-xl border border-zinc-300 bg-zinc-50 px-3 py-2 text-sm font-semibold outline-none focus:border-orange-500 dark:border-zinc-700 dark:bg-obsidian-950 dark:text-white"
              >
                <option value="auto">Inside Bar Bot ₹5L (10 slots, +20%/-10%)</option>
                <option value="momentum">Weekly Momentum Bot ₹5L (20 slots, 20% Trail SL)</option>
                <option value="manual">Kiran&apos;s Portfolio (Manual ₹5L)</option>
              </select>
            </div>
          )}
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-xs font-semibold text-zinc-600 dark:text-zinc-400">NSE Symbol</label>
              <input
                required
                value={symbol}
                onChange={(e) => setSymbol(e.target.value.toUpperCase())}
                placeholder="LAURUSLABS"
                className="mt-1 w-full rounded-xl border border-zinc-300 bg-zinc-50 px-3 py-2 text-sm font-semibold uppercase outline-none focus:border-orange-500 dark:border-zinc-700 dark:bg-obsidian-950 dark:text-white"
              />
            </div>
            <div>
              <label className="text-xs font-semibold text-zinc-600 dark:text-zinc-400">Entry Date</label>
              <input
                required
                type="date"
                value={entryDate}
                onChange={(e) => setEntryDate(e.target.value)}
                className="mt-1 w-full rounded-xl border border-zinc-300 bg-zinc-50 px-3 py-2 text-sm outline-none focus:border-orange-500 dark:border-zinc-700 dark:bg-obsidian-950 dark:text-white"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-xs font-semibold text-zinc-600 dark:text-zinc-400">Buy Price (₹)</label>
              <input
                required
                type="number"
                step="0.05"
                min="1"
                value={entryPrice}
                onChange={(e) => {
                  const val = e.target.value;
                  setEntryPrice(val);
                  const n = Number(val);
                  if (n > 0 && !prefillSignal) {
                    setQty(String(Math.max(1, Math.floor(slotAllocation / n))));
                  }
                }}
                className="mt-1 w-full rounded-xl border border-zinc-300 bg-zinc-50 px-3 py-2 text-sm tabular-nums outline-none focus:border-orange-500 dark:border-zinc-700 dark:bg-obsidian-950 dark:text-white"
              />
            </div>
            <div>
              <label className="text-xs font-semibold text-zinc-600 dark:text-zinc-400">Quantity</label>
              <input
                required
                type="number"
                min="1"
                value={qty}
                onChange={(e) => setQty(e.target.value)}
                className="mt-1 w-full rounded-xl border border-zinc-300 bg-zinc-50 px-3 py-2 text-sm tabular-nums outline-none focus:border-orange-500 dark:border-zinc-700 dark:bg-obsidian-950 dark:text-white"
              />
            </div>
          </div>

          <div className="grid grid-cols-3 gap-2 rounded-xl border border-zinc-200 bg-zinc-50 p-3 text-xs dark:border-zinc-800 dark:bg-obsidian-950">
            <div>
              <div className="text-zinc-500">Invested</div>
              <div className="font-bold text-zinc-900 dark:text-white">
                ₹{Math.round(invested).toLocaleString("en-IN")}
              </div>
            </div>
            <div>
              <div className="text-zinc-500">{isTrailing ? "Target" : `Target (+${targetPct}%)`}</div>
              <div className="font-bold text-emerald-500">
                {isTrailing ? "Trail 20%" : `₹${targetPx.toFixed(2)}`}
              </div>
            </div>
            <div>
              <div className="text-zinc-500">{isTrailing ? `Init Trail SL (-${effSlPct}%)` : `SL (-${effSlPct}%)`}</div>
              <div className="font-bold text-rose-500">₹{slPx.toFixed(2)}</div>
            </div>
          </div>

          <div>
            <label className="text-xs font-semibold text-zinc-600 dark:text-zinc-400">Notes</label>
            <input
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Optional entry notes..."
              className="mt-1 w-full rounded-xl border border-zinc-300 bg-zinc-50 px-3 py-2 text-sm outline-none focus:border-orange-500 dark:border-zinc-700 dark:bg-obsidian-950 dark:text-white"
            />
          </div>

          <label className="flex items-center gap-2 text-xs text-zinc-600 dark:text-zinc-400">
            <input
              type="checkbox"
              checked={allowOverride}
              onChange={(e) => setAllowOverride(e.target.checked)}
              className="rounded border-zinc-600 accent-orange-500"
            />
            Override regime / slot / cash guard (for manual forward-test logging)
          </label>

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-xl border border-zinc-300 px-4 py-2 text-sm font-medium text-zinc-700 hover:bg-zinc-100 dark:border-zinc-700 dark:text-zinc-300 dark:hover:bg-zinc-800"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="rounded-xl bg-orange-500 px-4 py-2 text-sm font-semibold text-black hover:bg-orange-400 disabled:opacity-60"
            >
              {submitting ? "Saving..." : "Confirm Paper Buy"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
