import { X } from "lucide-react";
import { useEffect, useState } from "react";
import { AuthRequiredError, closePaperTrade } from "../api/client";
import type { PaperTrade } from "../types/api";

interface CloseTradeModalProps {
  trade: PaperTrade | null;
  onClose: () => void;
  onSuccess: () => void;
  onRequireKey: () => void;
}

export function CloseTradeModal({ trade, onClose, onSuccess, onRequireKey }: CloseTradeModalProps) {
  const [exitDate, setExitDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [exitPrice, setExitPrice] = useState("");
  const [exitReason, setExitReason] = useState<"TARGET" | "SL" | "TRAIL_SL" | "MANUAL">("MANUAL");
  const [notes, setNotes] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!trade) return;
    setError(null);
    setExitDate(new Date().toISOString().slice(0, 10));
    const px = trade.live_cmp ?? trade.entry_price;
    setExitPrice(String(px));
    if (trade.target_price != null && px >= trade.target_price) {
      setExitReason("TARGET");
    } else if (px <= trade.sl_price) {
      setExitReason(trade.exit_mode === "trailing_sl" ? "TRAIL_SL" : "SL");
    } else {
      setExitReason("MANUAL");
    }
    setNotes(trade.notes || "");
  }, [trade]);

  if (!trade) return null;

  const pxNum = Number(exitPrice) || 0;
  const estPnl = pxNum * trade.qty - trade.invested_amount;
  const estRet = trade.invested_amount > 0 ? (estPnl / trade.invested_amount) * 100 : 0;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      await closePaperTrade(trade.id, {
        exit_date: exitDate,
        exit_price: Number(exitPrice),
        exit_reason: exitReason,
        notes,
      });
      onSuccess();
      onClose();
    } catch (err) {
      if (err instanceof AuthRequiredError) {
        onRequireKey();
      }
      setError(err instanceof Error ? err.message : "Failed to close trade");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
      <div className="w-full max-w-md rounded-2xl border border-orange-500/40 bg-white p-6 shadow-2xl dark:bg-obsidian-900">
        <div className="flex items-center justify-between">
          <h3 className="text-base font-bold text-zinc-900 dark:text-white">
            Close Position: <span className="text-orange-500">{trade.symbol}</span>
          </h3>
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
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-xs font-semibold text-zinc-600 dark:text-zinc-400">Exit Date</label>
              <input
                required
                type="date"
                value={exitDate}
                onChange={(e) => setExitDate(e.target.value)}
                className="mt-1 w-full rounded-xl border border-zinc-300 bg-zinc-50 px-3 py-2 text-sm outline-none focus:border-orange-500 dark:border-zinc-700 dark:bg-obsidian-950 dark:text-white"
              />
            </div>
            <div>
              <label className="text-xs font-semibold text-zinc-600 dark:text-zinc-400">Exit Price (₹)</label>
              <input
                required
                type="number"
                step="0.05"
                min="0.05"
                value={exitPrice}
                onChange={(e) => setExitPrice(e.target.value)}
                className="mt-1 w-full rounded-xl border border-zinc-300 bg-zinc-50 px-3 py-2 text-sm tabular-nums outline-none focus:border-orange-500 dark:border-zinc-700 dark:bg-obsidian-950 dark:text-white"
              />
            </div>
          </div>

          <div>
            <label className="text-xs font-semibold text-zinc-600 dark:text-zinc-400">Exit Reason</label>
            <select
              value={exitReason}
              onChange={(e) => setExitReason(e.target.value as "TARGET" | "SL" | "TRAIL_SL" | "MANUAL")}
              className="mt-1 w-full rounded-xl border border-zinc-300 bg-zinc-50 px-3 py-2 text-sm outline-none focus:border-orange-500 dark:border-zinc-700 dark:bg-obsidian-950 dark:text-white"
            >
              {trade.exit_mode === "trailing_sl" ? (
                <option value="TRAIL_SL">TRAIL_SL (-{trade.trail_pct ?? 20}%)</option>
              ) : (
                <>
                  <option value="TARGET">TARGET (+20%)</option>
                  <option value="SL">STOPLOSS (-10%)</option>
                </>
              )}
              <option value="MANUAL">MANUAL</option>
            </select>
          </div>

          <div className="flex items-center justify-between rounded-xl border border-zinc-200 bg-zinc-50 px-3.5 py-2.5 text-sm dark:border-zinc-800 dark:bg-obsidian-950">
            <span className="text-xs text-zinc-500">Estimated Realized P&amp;L</span>
            <span className={`font-bold tabular-nums ${estPnl >= 0 ? "text-emerald-500" : "text-rose-500"}`}>
              {estPnl >= 0 ? "+" : "-"}₹{Math.abs(Math.round(estPnl)).toLocaleString("en-IN")} ({estRet >= 0 ? "+" : ""}
              {estRet.toFixed(2)}%)
            </span>
          </div>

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
              {submitting ? "Closing..." : "Confirm Exit"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
