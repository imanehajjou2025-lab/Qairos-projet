import type { ButtonHTMLAttributes, ReactNode } from 'react';
import { Loader2 } from 'lucide-react';

type Variant = 'primary' | 'secondary' | 'ghost' | 'danger';
type Size = 'sm' | 'md';

const VARIANTS: Record<Variant, string> = {
  primary: 'fx-btn-primary bg-primary text-white disabled:shadow-none',
  secondary:
    'bg-surface-2 text-fg border border-line hover:border-accent/70 hover:bg-surface-3 hover:shadow-[0_0_16px_-6px_var(--color-accent)]',
  ghost: 'text-fg-muted hover:text-fg hover:bg-surface-2',
  // Rouge réservé aux actions destructrices / liées aux menaces (IC-10.B)
  danger:
    'bg-danger/10 text-danger border border-danger/50 hover:bg-danger/20 hover:shadow-[0_0_18px_-6px_var(--color-danger)]',
};

const SIZES: Record<Size, string> = {
  sm: 'h-8 px-3 text-xs gap-1.5',
  md: 'h-10 px-4 text-sm gap-2',
};

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: Size;
  icon?: ReactNode;
  loading?: boolean;
}

export function Button({
  variant = 'secondary',
  size = 'md',
  icon,
  loading = false,
  children,
  className = '',
  disabled,
  ...rest
}: ButtonProps) {
  return (
    <button
      type="button"
      {...rest}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={`fx-btn inline-flex shrink-0 items-center justify-center rounded-[var(--radius-control)] font-semibold whitespace-nowrap disabled:cursor-not-allowed disabled:opacity-50 ${VARIANTS[variant]} ${SIZES[size]} ${className}`}
    >
      {loading ? <Loader2 className="size-4 animate-spin" aria-hidden /> : icon}
      {children}
    </button>
  );
}
