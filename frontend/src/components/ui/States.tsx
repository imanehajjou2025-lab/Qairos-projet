import type { ReactNode } from 'react';
import { AlertTriangle, History, Inbox, RefreshCw, WifiOff } from 'lucide-react';
import type { ApiError } from '../../services/api';
import { Button } from './Button';
import { formatDate } from '../../services/format';

export function Skeleton({ className = '' }: { className?: string }) {
  return <div className={`fx-skeleton rounded-md ${className}`} aria-hidden />;
}

export function LoadingState({ rows = 4, label = 'Chargement…' }: { rows?: number; label?: string }) {
  return (
    <div role="status" aria-live="polite" className="space-y-3 p-5">
      <span className="sr-only">{label}</span>
      {Array.from({ length: rows }, (_, i) => (
        <Skeleton key={i} className="h-9 w-full" />
      ))}
    </div>
  );
}

export function ErrorState({
  error,
  onRetry,
  compact = false,
}: {
  error: ApiError;
  onRetry?: () => void;
  compact?: boolean;
}) {
  const Icon = error.isUnreachable ? WifiOff : AlertTriangle;
  return (
    <div
      role="alert"
      className={`flex flex-col items-center gap-3 text-center ${compact ? 'p-4' : 'px-6 py-12'}`}
    >
      <div className="flex size-11 items-center justify-center rounded-full border border-danger/40 bg-danger/10 text-danger">
        <Icon className="size-5" aria-hidden />
      </div>
      <div>
        <p className="font-semibold text-fg">{error.title}</p>
        <p className="mt-1 max-w-xl text-sm text-fg-muted">{error.detail}</p>
        <p className="mt-2 font-mono text-[11px] text-fg-subtle">code : {error.code}</p>
      </div>
      {onRetry && (
        <Button size="sm" icon={<RefreshCw className="size-3.5" />} onClick={onRetry}>
          Réessayer
        </Button>
      )}
    </div>
  );
}

export function EmptyState({
  title,
  children,
  icon,
}: {
  title: string;
  children?: ReactNode;
  icon?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center gap-2 px-6 py-12 text-center">
      <div className="fx-float flex size-12 items-center justify-center rounded-2xl border border-accent/35 bg-accent/10 text-accent shadow-[0_0_20px_-6px_var(--color-accent)]">
        {icon ?? <Inbox className="size-5" aria-hidden />}
      </div>
      <p className="font-semibold text-fg">{title}</p>
      {children && <div className="max-w-lg text-sm text-fg-muted">{children}</div>}
    </div>
  );
}

export function ProgressBar({
  value,
  tone = 'accent',
}: {
  value: number;
  tone?: 'accent' | 'success' | 'danger';
}) {
  const color = tone === 'success' ? 'bg-success' : tone === 'danger' ? 'bg-danger' : 'bg-signature';
  return (
    <div
      className="h-1.5 w-full overflow-hidden rounded-full bg-surface-3"
      role="progressbar"
      aria-valuenow={value}
      aria-valuemin={0}
      aria-valuemax={100}
    >
      <div
        className={`fx-bar h-full rounded-full shadow-[0_0_10px_-2px_var(--color-accent)] transition-[width] duration-500 ${color}`}
        style={{ width: `${Math.max(0, Math.min(100, value))}%` }}
      />
    </div>
  );
}

/**
 * Bandeau affiché quand l'API est en erreur alors que des données plus anciennes sont affichées :
 * « API indisponible — Dernières valeurs connues », avec la date de la dernière actualisation réussie.
 * Les données ne sont jamais présentées comme l'état actuel.
 */
export function StaleNotice({
  error,
  updatedAt,
  onRetry,
}: {
  error: ApiError;
  updatedAt: Date | null;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      data-testid="stale-notice"
      className="flex flex-wrap items-center gap-3 border-b border-warning/40 bg-warning/10 px-5 py-3"
    >
      <History className="size-5 shrink-0 text-warning" aria-hidden />
      <div className="min-w-0 flex-1 text-sm">
        <p className="font-semibold text-warning">
          {error.isUnreachable ? 'API indisponible' : error.title} — Dernières valeurs connues
        </p>
        <p className="text-xs text-fg-muted">
          Dernière actualisation réussie :{' '}
          <time
            dateTime={updatedAt?.toISOString()}
            className="font-semibold text-fg"
            data-testid="stale-updated-at"
          >
            {updatedAt ? formatDate(updatedAt.toISOString()) : 'inconnue'}
          </time>
          . Ces informations peuvent ne plus correspondre à l'état actuel.
          <span className="ml-1 font-mono text-[11px] text-fg-subtle">({error.code})</span>
        </p>
      </div>
      {onRetry && (
        <Button size="sm" icon={<RefreshCw className="size-3.5" />} onClick={onRetry}>
          Réessayer
        </Button>
      )}
    </div>
  );
}

/** Erreur API : bandeau « dernières valeurs connues » si des données existent, sinon état d'erreur complet. */
export function ApiProblem({
  error,
  stale,
  updatedAt,
  onRetry,
  compact = false,
}: {
  error: ApiError | null;
  stale: boolean;
  updatedAt: Date | null;
  onRetry?: () => void;
  compact?: boolean;
}) {
  if (!error) return null;
  return stale ? (
    <StaleNotice error={error} updatedAt={updatedAt} onRetry={onRetry} />
  ) : (
    <ErrorState error={error} onRetry={onRetry} compact={compact} />
  );
}

/** Zone de données : estompée et annoncée comme ancienne lorsque les données sont périmées. */
export function StaleRegion({ stale, children }: { stale: boolean; children: ReactNode }) {
  return (
    <div
      data-stale={stale || undefined}
      aria-description={stale ? 'Dernières valeurs connues, peut-être plus à jour' : undefined}
      className={stale ? 'opacity-60 saturate-50 transition-opacity' : undefined}
    >
      {children}
    </div>
  );
}
