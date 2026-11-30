import type { ComponentProps, ReactNode } from "react";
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

export function Logo({ size = 22 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden="true">
      <path d="M8 32 Q32 10 56 32" fill="none" stroke="#3B82F6" strokeWidth="5.5" strokeLinecap="round" />
      <path d="M8 32 Q32 54 56 32" fill="none" stroke="#EF4444" strokeWidth="5.5" strokeLinecap="round" />
      <circle cx="32" cy="32" r="6.5" fill="#8B5CF6" />
    </svg>
  );
}

const SEVERITY: Record<Severity, string> = {
  critical: "bg-red-500/15 text-red-300 ring-red-500/30",
  high: "bg-orange-500/15 text-orange-300 ring-orange-500/30",
  medium: "bg-amber-400/12 text-amber-200 ring-amber-400/25",
  low: "bg-sky-400/12 text-sky-200 ring-sky-400/25",
  info: "bg-zinc-400/10 text-zinc-300 ring-zinc-400/20",
};

export const SEVERITY_DOT: Record<Severity, string> = {
  critical: "bg-red-400",
  high: "bg-orange-400",
  medium: "bg-amber-300",
  low: "bg-sky-300",
  info: "bg-zinc-400",
};

export const SEVERITIES: Severity[] = ["critical", "high", "medium", "low", "info"];

export function SeverityBadge({ severity }: { severity: Severity }) {
  return (
    <span
      className={cx(
        "inline-flex min-w-16 items-center justify-center rounded px-1.5 py-0.5 text-[11px] font-medium uppercase tracking-wide ring-1 ring-inset",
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
  needs_review: "text-amber-200",
  rejected: "text-dim line-through",
  not_applicable: "text-dim",
};

export function StatusText({ status }: { status: Status }) {
  return <span className={cx("text-[12.5px]", STATUS[status])}>{status.replace("_", " ")}</span>;
}

const VERDICT: Record<Verdict, { label: string; tone: string }> = {
  blocked: { label: "Blocked", tone: "bg-red-500/15 text-red-200 ring-red-500/35" },
  insufficient_coverage: {
    label: "Insufficient coverage",
    tone: "bg-amber-400/12 text-amber-200 ring-amber-400/30",
  },
  review_required: { label: "Review required", tone: "bg-violet-500/15 text-violet-200 ring-violet-400/30" },
  conditional_pass: {
    label: "Conditional pass",
    tone: "bg-emerald-500/12 text-emerald-200 ring-emerald-400/30",
  },
};

export function VerdictBadge({ verdict, large = false }: { verdict: Verdict | null; large?: boolean }) {
  if (!verdict) return <span className="text-dim">—</span>;
  const { label, tone } = VERDICT[verdict];
  return (
    <span
      className={cx(
        "inline-flex items-center rounded-md font-medium ring-1 ring-inset",
        large ? "px-2.5 py-1 text-sm" : "px-1.5 py-0.5 text-[11.5px]",
        tone,
      )}
    >
      {label}
    </span>
  );
}

type ButtonProps = ComponentProps<"button"> & {
  variant?: "primary" | "secondary" | "ghost" | "danger";
  size?: "sm" | "md";
};

export function Button({ variant = "secondary", size = "md", className, ...props }: ButtonProps) {
  return (
    <button
      type="button"
      {...props}
      className={cx(
        "inline-flex items-center justify-center gap-1.5 rounded-md font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50",
        size === "sm" ? "h-7 px-2.5 text-[12.5px]" : "h-8 px-3 text-[13px]",
        variant === "primary" && "bg-accent text-white hover:bg-violet-500",
        variant === "secondary" && "bg-ink-800 text-fg ring-1 ring-inset ring-line hover:bg-ink-700",
        variant === "ghost" && "text-muted hover:bg-ink-800 hover:text-fg",
        variant === "danger" && "text-red-300 ring-1 ring-inset ring-red-500/30 hover:bg-red-500/10",
        className,
      )}
    />
  );
}

export function Card({
  title,
  action,
  children,
  className,
  padded = true,
}: {
  title?: ReactNode;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
  padded?: boolean;
}) {
  return (
    <section className={cx("rounded-lg border border-line bg-ink-900", className)}>
      {title !== undefined && (
        <header className="flex items-center justify-between gap-3 border-b border-line px-4 py-2.5">
          <h2 className="text-[13px] font-semibold text-fg">{title}</h2>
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
}: {
  title: string;
  subtitle?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-[19px] font-semibold tracking-tight">{title}</h1>
        {subtitle && <p className="mt-0.5 text-muted">{subtitle}</p>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
  );
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="rounded-lg border border-dashed border-line px-6 py-10 text-center">
      <p className="font-medium">{title}</p>
      {children && <div className="mx-auto mt-1.5 max-w-md text-muted">{children}</div>}
    </div>
  );
}

export function Spinner({ className }: { className?: string }) {
  return (
    <span
      role="status"
      aria-label="Loading"
      className={cx(
        "inline-block size-3.5 animate-spin rounded-full border-2 border-ink-700 border-t-accent-soft",
        className,
      )}
    />
  );
}

export function ErrorNote({ children }: { children: ReactNode }) {
  return (
    <div role="alert" className="rounded-md border border-red-500/25 bg-red-500/8 px-3 py-2 text-red-200">
      {children}
    </div>
  );
}

export function Code({ text, startLine = 1, path }: { text: string; startLine?: number; path?: string }) {
  const lines = text.split("\n");
  return (
    <figure className="overflow-hidden rounded-md border border-line bg-ink-950">
      {path && (
        <figcaption className="border-b border-line px-3 py-1.5 font-mono text-[11.5px] text-muted">
          {path}
        </figcaption>
      )}
      <pre className="scroll-thin overflow-x-auto py-2 font-mono text-[12.5px] leading-[1.55]">
        {lines.map((line, index) => (
          <div key={index} className="flex">
            <span className="w-12 shrink-0 select-none pr-3 text-right text-dim">{startLine + index}</span>
            <code className="whitespace-pre pr-4">{line || " "}</code>
          </div>
        ))}
      </pre>
    </figure>
  );
}

export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1 block text-[12.5px] font-medium text-muted">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-[12px] text-dim">{hint}</span>}
    </label>
  );
}

export const inputClass =
  "h-8 rounded-md border border-line bg-ink-950 px-2.5 text-[13px] text-fg placeholder:text-dim focus:border-accent/60 focus:outline-none";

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
    <label className="flex cursor-pointer items-start gap-2 text-[13px]">
      <input
        type="checkbox"
        checked={checked}
        onChange={(event) => onChange(event.target.checked)}
        className="mt-0.5 size-3.5 accent-violet-500"
      />
      <span>{children}</span>
    </label>
  );
}
