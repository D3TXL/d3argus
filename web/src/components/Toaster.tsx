import { AlertTriangle, CheckCircle2, Info, X } from "lucide-react";
import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";
import { cx } from "./ui";

type Tone = "success" | "error" | "info";

interface Toast {
  id: number;
  title: string;
  body?: string;
  tone: Tone;
}

type Push = (toast: { title: string; body?: string; tone?: Tone }) => void;

const ToastContext = createContext<Push>(() => undefined);

const ICON = {
  success: <CheckCircle2 className="size-4 text-signal" />,
  error: <AlertTriangle className="size-4 text-[#ff8ea2]" />,
  info: <Info className="size-4 text-cyan" />,
};

let next = 1;

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const dismiss = useCallback((id: number) => setToasts((all) => all.filter((t) => t.id !== id)), []);
  const push = useCallback<Push>(
    ({ title, body, tone = "info" }) => {
      const id = next++;
      setToasts((all) => [...all.slice(-3), { id, title, body, tone }]);
      window.setTimeout(() => dismiss(id), tone === "error" ? 7000 : 4500);
    },
    [dismiss],
  );
  const value = useMemo(() => push, [push]);
  return (
    <ToastContext.Provider value={value}>
      {children}
      <div
        aria-live="polite"
        className="pointer-events-none fixed right-4 bottom-4 z-50 flex w-80 flex-col gap-2"
      >
        {toasts.map((toast) => (
          <div
            key={toast.id}
            role={toast.tone === "error" ? "alert" : "status"}
            className={cx(
              "pointer-events-auto flex animate-rise items-start gap-2.5 rounded-xl border bg-ink-850/95 px-3.5 py-3 shadow-[0_16px_40px_-12px_rgb(0_0_0/0.7)] backdrop-blur",
              toast.tone === "error" ? "border-[#ff4d6d]/30" : "border-line-strong",
            )}
          >
            <span className="mt-px">{ICON[toast.tone]}</span>
            <div className="min-w-0 flex-1">
              <p className="text-[13px] font-medium">{toast.title}</p>
              {toast.body && <p className="mt-0.5 text-[12px] text-muted">{toast.body}</p>}
            </div>
            <button
              type="button"
              aria-label="Dismiss"
              onClick={() => dismiss(toast.id)}
              className="rounded p-0.5 text-dim hover:text-fg"
            >
              <X className="size-3.5" />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast(): Push {
  return useContext(ToastContext);
}
