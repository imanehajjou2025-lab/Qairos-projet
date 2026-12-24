import type { InputHTMLAttributes, ReactNode, SelectHTMLAttributes } from 'react';

const control =
  'h-10 w-full rounded-[var(--radius-control)] border border-line bg-canvas/60 px-3 text-sm text-fg placeholder:text-fg-subtle transition-[border-color,box-shadow,background-color] duration-200 hover:border-accent/60 focus:border-accent focus:bg-surface focus:outline-none focus-visible:outline-none focus:ring-4 focus:ring-accent/20 focus:shadow-[0_0_18px_-6px_var(--color-accent)] disabled:opacity-50';

export function Field({
  label,
  htmlFor,
  error,
  hint,
  children,
}: {
  label: string;
  htmlFor: string;
  error?: string;
  hint?: string;
  children: ReactNode;
}) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={htmlFor} className="block text-xs font-semibold text-fg-muted">
        {label}
      </label>
      {children}
      {error ? (
        <p className="text-xs text-danger" role="alert">
          {error}
        </p>
      ) : (
        hint && <p className="text-xs text-fg-subtle">{hint}</p>
      )}
    </div>
  );
}

export function Input(props: InputHTMLAttributes<HTMLInputElement>) {
  return <input {...props} className={`${control} ${props.className ?? ''}`} />;
}

export function Select(props: SelectHTMLAttributes<HTMLSelectElement>) {
  return <select {...props} className={`${control} pr-9 font-medium ${props.className ?? ''}`} />;
}
