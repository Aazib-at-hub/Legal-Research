import { CheckCircle2, AlertTriangle, HelpCircle, XCircle, FileWarning } from "lucide-react";

const STYLES: Record<string, { bg: string; text: string; label: string; Icon: typeof CheckCircle2 }> = {
  VERIFIED: { bg: "bg-emerald-50 border-emerald-200", text: "text-emerald-800", label: "Verified in source", Icon: CheckCircle2 },
  PARTIALLY_VERIFIED: { bg: "bg-amber-50 border-amber-200", text: "text-amber-800", label: "Partially verified", Icon: AlertTriangle },
  QUOTATION_MISMATCH: { bg: "bg-rose-50 border-rose-200", text: "text-rose-800", label: "Quotation mismatch", Icon: FileWarning },
  CONFLICTING_SOURCE: { bg: "bg-rose-50 border-rose-200", text: "text-rose-800", label: "Conflicting source", Icon: XCircle },
  SOURCE_NOT_FOUND: { bg: "bg-slate-100 border-slate-300", text: "text-slate-700", label: "Source not found", Icon: HelpCircle },
  UNVERIFIED: { bg: "bg-slate-100 border-slate-300", text: "text-slate-700", label: "Unverified", Icon: HelpCircle },
};

export function VerificationBadge({ status }: { status: string }) {
  const cfg = STYLES[status] || STYLES.UNVERIFIED;
  const Icon = cfg.Icon;
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-xs font-medium ${cfg.bg} ${cfg.text}`}>
      <Icon className="h-3.5 w-3.5" aria-hidden="true" />
      <span>{cfg.label}</span>
    </span>
  );
}
