import { Check, Copy } from "lucide-react";
import { useState, type ComponentProps, type ReactNode } from "react";
import type { Severity, Status, Verdict } from "../api";

/** Keyboard activation for clickable rows. preventDefault stops the same Enter from also
 * activating whatever receives focus next (for example a dialog's close button). */
export function onActivate(action: () => void) {
  return (event: { key: string; preventDefault: () => void }) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      action();
    }
  };
}

export function cx(...parts: (string | false | null | undefined)[]): string {
  return parts.filter(Boolean).join(" ");
}

export function Logo({ size = 22, className }: { size?: number; className?: string }) {
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden="true" className={className}>
      <defs>
        <radialGradient id="d3-core" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#c4b5ff" />
          <stop offset="100%" stopColor="#7b61ff" />
        </radialGradient>
      </defs>
      <path d="M7 32 Q32 8 57 32" fill="none" stroke="#3b82f6" strokeWidth="5.5" strokeLinecap="round" />
      <path d="M7 32 Q32 56 57 32" fill="none" stroke="#ef4444" strokeWidth="5.5" strokeLinecap="round" />
      <circle cx="32" cy="32" r="7.5" fill="url(#d3-core)" />
    </svg>
  );
}

const SEVERITY: Record<Severity, string> = {
  critical: "bg-[#ff4d6d]/14 text-[#ff8ea2] ring-[#ff4d6d]/35",
  high: "bg-[#ff8a3d]/13 text-[#ffb27f] ring-[#ff8a3d]/32",
  medium: "bg-[#f5c451]/11 text-[#f7d687] ring-[#f5c451]/28",
  low: "bg-[#5cc8ff]/11 text-[#9fdcff] ring-[#5cc8ff]/26",
  info: "bg-zinc-400/10 text-zinc-300 ring-zinc-400/20",
};

export const SEVERITY_HEX: Record<Severity, string> = {
  critical: "#ff4d6d",
  high: "#ff8a3d",
  medium: "#f5c451",
  low: "#5cc8ff",
  info: "#8b96a8",
};

export const SEVERITY_DOT: Record<Severity, string> = {
  critical: "bg-[#ff4d6d]",
  high: "bg-[#ff8a3d]",
  medium: "bg-[#f5c451]",
  low: "bg-[#5cc8ff]",
  info: "bg-[#8b96a8]",
};

export const SEVERITIES: Severity[] = ["critical", "high", "medium", "low", "info"];

export function SeverityBadge({ severity }: { severity: Severity }) {
  return (
    <span
      className={cx(
        "inline-flex h-5 min-w-[4.25rem] items-center justify-center gap-1 rounded-[5px] px-1.5 font-mono text-[10.5px] font-semibold uppercase tracking-[0.06em] ring-1 ring-inset",
        SEVERITY[severity],
      )}
    >
      {severity}
    </span>
  );
}

const STATUS: Record<Status, string> = {
  confirmed: "text-fg",
  probable: "text-muted",
  needs_review: "text-[#f7d687]",
  rejected: "text-dim line-through",
  not_applicable: "text-dim",
};

const STATUS_DOT: Record<Status, string> = {
  confirmed: "bg-fg",
  probable: "bg-muted",
  needs_review: "bg-[#f5c451]",
  rejected: "bg-dim",
  not_applicable: "bg-dim",
};

export function StatusText({ status }: { status: Status }) {
  return (
    <span className={cx("inline-flex items-center gap-1.5 text-[12.5px]", STATUS[status])}>
      <span className={cx("size-1.5 rounded-full", STATUS_DOT[status])} />
      {status.replace("_", " ")}
    </span>
  );
}

export const VERDICT: Record<Verdict, { label: string; tone: string; hex: string }> = {
  blocked: { label: "Blocked", tone: "bg-[#ff4d6d]/14 text-[#ffa3b3] ring-[#ff4d6d]/40", hex: "#ff4d6d" },
  insufficient_coverage: {
    label: "Insufficient coverage",
    tone: "bg-[#f5c451]/12 text-[#f7d687] ring-[#f5c451]/35",
    hex: "#f5c451",
  },
  review_required: {
    label: "Review required",
    tone: "bg-accent/15 text-accent-soft ring-accent/40",
    hex: "#a897ff",
  },
  conditional_pass: {
    label: "Conditional pass",
    tone: "bg-signal/12 text-signal ring-signal/35",
    hex: "#3ee6a0",
  },
};

export function VerdictBadge({ verdict, large = false }: { verdict: Verdict | null; large?: boolean }) {
  if (!verdict) return <span className="text-dim">—</span>;
  const { label, tone } = VERDICT[verdict];
  return (
    <span
      className={cx(
        "inline-flex items-center gap-1.5 rounded-md font-medium ring-1 ring-inset",
        large ? "h-7 px-2.5 text-[13px]" : "h-5 px-1.5 text-[11.5px]",
        tone,
      )}
    >
      <span className="size-1.5 rounded-full bg-current" />
      {label}
    </span>
  );
}

type ButtonProps = ComponentProps<"button"> & {
  variant?: "primary" | "secondary" | "ghost" | "danger" | "signal";
  size?: "xs" | "sm" | "md" | "lg";
};

export function Button({ variant = "secondary", size = "md", className, ...props }: ButtonProps) {
  return (
    <button
      type="button"
      {...props}
      className={cx(
        "inline-flex shrink-0 items-center justify-center gap-1.5 rounded-lg font-medium whitespace-nowrap transition-[background,color,box-shadow,transform] duration-150 active:translate-y-px disabled:pointer-events-none disabled:opacity-45",
        size === "xs" && "h-6 rounded-md px-2 text-[11.5px]",
        size === "sm" && "h-7 rounded-md px-2.5 text-[12.5px]",
        size === "md" && "h-8 px-3 text-[13px]",
        size === "lg" && "h-10 px-4 text-[13.5px]",
        variant === "primary" &&
          "bg-gradient-to-b from-[#8a73ff] to-[#6b4ff6] text-white shadow-[inset_0_1px_0_rgb(255_255_255/0.2),0_1px_2px_rgb(0_0_0/0.4),0_0_0_1px_rgb(123_97_255/0.6)] hover:from-[#9683ff] hover:to-[#7559ff]",
        variant === "signal" &&
          "bg-signal/12 text-signal ring-1 ring-inset ring-signal/35 hover:bg-signal/18",
        variant === "secondary" &&
          "bg-ink-800 text-fg shadow-[inset_0_1px_0_rgb(255_255_255/0.04)] ring-1 ring-inset ring-line-strong hover:bg-ink-750",
        variant === "ghost" && "text-muted hover:bg-ink-800 hover:text-fg",
        variant === "danger" && "text-[#ff8ea2] ring-1 ring-inset ring-[#ff4d6d]/30 hover:bg-[#ff4d6d]/10",
        className,
      )}
    />
  );
}

export function Kbd({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <kbd
      className={cx(
        "inline-flex h-[18px] min-w-[18px] items-center justify-center rounded border border-line-strong bg-ink-800 px-1 font-sans text-[10.5px] font-medium text-muted shadow-[inset_0_-1px_0_rgb(0_0_0/0.4)]",
        className,
      )}
    >
      {children}
    </kbd>
  );
}

export function Card({
  title,
  icon,
  action,
  children,
  className,
  padded = true,
}: {
  title?: ReactNode;
  icon?: ReactNode;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
  padded?: boolean;
}) {
  return (
    <section className={cx("panel", className)}>
      {title !== undefined && (
        <header className="flex h-11 items-center justify-between gap-3 border-b border-line px-4">
          <h2 className="flex items-center gap-2 text-[12.5px] font-semibold tracking-[-0.005em] text-fg">
            {icon && <span className="text-dim [&>svg]:size-3.5">{icon}</span>}
            {title}
          </h2>
          {action}
        </header>
      )}
      <div className={padded ? "p-4" : undefined}>{children}</div>
    </section>
  );
}

export function PageHeader({
  title,
  subtitle,
  actions,
  eyebrow,
}: {
  title: string;
  subtitle?: ReactNode;
  actions?: ReactNode;
  eyebrow?: ReactNode;
}) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div className="min-w-0">
        {eyebrow && (
          <div className="mb-1.5 font-mono text-[10.5px] font-medium uppercase tracking-[0.14em] text-dim">
            {eyebrow}
          </div>
        )}
        <h1 className="text-[22px] font-semibold tracking-[-0.02em]">{title}</h1>
        {subtitle && <p className="mt-1 text-[13px] text-muted">{subtitle}</p>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
  );
}

export function Empty({
  title,
  children,
  icon,
  action,
}: {
  title: string;
  children?: ReactNode;
  icon?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="relative overflow-hidden rounded-xl border border-dashed border-line-strong px-6 py-12 text-center">
      <div className="bg-grid pointer-events-none absolute inset-0 opacity-60" />
      <div className="relative">
        {icon && (
          <div className="mx-auto mb-3 flex size-10 items-center justify-center rounded-xl border border-line-strong bg-ink-850 text-muted [&>svg]:size-5">
            {icon}
          </div>
        )}
        <p className="text-[14px] font-medium">{title}</p>
        {children && <div className="mx-auto mt-1.5 max-w-md text-muted">{children}</div>}
        {action && <div className="mt-4 flex justify-center">{action}</div>}
      </div>
    </div>
  );
}

export function Spinner({ className }: { className?: string }) {
  return (
    <span
      role="status"
      aria-label="Loading"
      className={cx(
        "inline-block size-3.5 animate-spin rounded-full border-[1.5px] border-ink-600 border-t-accent-soft",
        className,
      )}
    />
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div aria-hidden="true" className={cx("skeleton", className)} />;
}

export function LoadingPage() {
  return (
    <div role="status" aria-label="Loading" className="space-y-4">
      <Skeleton className="h-7 w-56" />
      <Skeleton className="h-4 w-96" />
      <div className="grid grid-cols-3 gap-4 pt-2">
        <Skeleton className="h-32" />
        <Skeleton className="h-32" />
        <Skeleton className="h-32" />
      </div>
      <Skeleton className="h-64" />
    </div>
  );
}

export function ErrorNote({ children }: { children: ReactNode }) {
  return (
    <div
      role="alert"
      className="rounded-lg border border-[#ff4d6d]/25 bg-[#ff4d6d]/[0.07] px-3 py-2 text-[12.5px] text-[#ffb3c0]"
    >
      {children}
    </div>
  );
}

export function CopyButton({ text, label = "Copy" }: { text: string; label?: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      aria-label={label}
      onClick={() => {
        void navigator.clipboard.writeText(text).then(() => {
          setCopied(true);
          window.setTimeout(() => setCopied(false), 1400);
        });
      }}
      className="inline-flex h-6 items-center gap-1 rounded-md px-1.5 text-[11px] text-dim transition-colors hover:bg-ink-750 hover:text-fg"
    >
      {copied ? <Check className="size-3.5 text-signal" /> : <Copy className="size-3.5" />}
      {copied ? "Copied" : label}
    </button>
  );
}

export function Code({ text, startLine = 1, path }: { text: string; startLine?: number; path?: string }) {
  const lines = text.split("\n");
  return (
    <figure className="overflow-hidden rounded-lg border border-line bg-[#05070a]">
      <figcaption className="flex h-8 items-center justify-between border-b border-line bg-ink-900/60 pl-3 pr-1.5">
        <span className="truncate font-mono text-[11.5px] text-muted">{path ?? "evidence"}</span>
        <CopyButton text={text} />
      </figcaption>
      <pre className="scroll-thin overflow-x-auto py-2.5 font-mono text-[12.5px] leading-[1.6]">
        {lines.map((line, index) => (
          <div key={index} className="flex hover:bg-white/[0.02]">
            <span className="w-12 shrink-0 select-none pr-3 text-right text-ink-600">
              {startLine + index}
            </span>
            <code className="whitespace-pre pr-4 text-[#d7deea]">{line || " "}</code>
          </div>
        ))}
      </pre>
    </figure>
  );
}

export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-[12px] font-medium text-muted">{label}</span>
      {children}
      {hint && <span className="mt-1.5 block text-[11.5px] text-dim">{hint}</span>}
    </label>
  );
}

export const inputClass =
  "h-8 rounded-lg border border-line-strong bg-ink-925 px-2.5 text-[13px] text-fg shadow-[inset_0_1px_2px_rgb(0_0_0/0.35)] transition-colors placeholder:text-dim hover:border-ink-600 focus:border-accent/70 focus:outline-none focus:ring-2 focus:ring-accent/20";

export function Checkbox({
  checked,
  onChange,
  children,
}: {
  checked: boolean;
  onChange: (value: boolean) => void;
  children: ReactNode;
}) {
  return (
    <label className="group flex cursor-pointer items-start gap-2.5 text-[13px]">
      <input
        type="checkbox"
        checked={checked}
        onChange={(event) => onChange(event.target.checked)}
        className="peer sr-only"
      />
      <span
        aria-hidden="true"
        className={cx(
          "mt-[2px] flex size-4 shrink-0 items-center justify-center rounded-[5px] border transition-colors peer-focus-visible:ring-2 peer-focus-visible:ring-accent-soft",
          checked ? "border-accent bg-accent text-white" : "border-ink-600 bg-ink-925 group-hover:border-dim",
        )}
      >
        {checked && <Check className="size-3" strokeWidth={3} />}
      </span>
      <span className="leading-snug">{children}</span>
    </label>
  );
}

export function Stat({
  label,
  value,
  tone = "text-fg",
  hint,
  onClick,
}: {
  label: string;
  value: ReactNode;
  tone?: string;
  hint?: ReactNode;
  onClick?: () => void;
}) {
  const body = (
    <>
      <div className="text-[11px] font-medium uppercase tracking-[0.08em] text-dim">{label}</div>
      <div className={cx("mt-1 text-[24px] font-semibold leading-tight tracking-[-0.02em] tabular", tone)}>
        {value}
      </div>
      {hint && <div className="mt-0.5 text-[12px] text-muted">{hint}</div>}
    </>
  );
  return onClick ? (
    <button
      type="button"
      onClick={onClick}
      className="rounded-xl border border-line bg-ink-925/70 px-4 py-3 text-left transition-colors hover:border-line-strong hover:bg-ink-850"
    >
      {body}
    </button>
  ) : (
    <div className="rounded-xl border border-line bg-ink-925/70 px-4 py-3">{body}</div>
  );
}

export function Segmented<T extends string>({
  value,
  options,
  onChange,
  label,
}: {
  value: T;
  options: { value: T; label: ReactNode }[];
  onChange: (value: T) => void;
  label: string;
}) {
  return (
    <div
      role="tablist"
      aria-label={label}
      className="flex rounded-lg bg-ink-925 p-0.5 ring-1 ring-inset ring-line"
    >
      {options.map((option) => (
        <button
          key={option.value}
          role="tab"
          type="button"
          aria-selected={value === option.value}
          onClick={() => onChange(option.value)}
          className={cx(
            "h-6 rounded-md px-2.5 text-[12px] font-medium transition-colors",
            value === option.value ? "bg-ink-700 text-fg shadow-sm" : "text-muted hover:text-fg",
          )}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}
