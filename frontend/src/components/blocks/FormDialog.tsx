import { useState, type FormEvent, type ReactNode } from 'react';
import { ApiError } from '../../services/api';
import { Button, type ButtonProps } from '../ui/Button';
import { Field, Input, Select } from '../ui/Form';
import { Modal } from '../ui/Overlay';
import { useToast } from '../ui/Toast';

export interface FieldSpec {
  name: string;
  label: string;
  /** `lines` : une valeur par ligne, envoyée comme liste. */
  type?:
    'text' | 'textarea' | 'number' | 'select' | 'checkbox' | 'date' | 'password' | 'email' | 'file' | 'lines';
  options?: { value: string; label: string }[];
  required?: boolean;
  min?: number;
  max?: number;
  step?: number;
  minLength?: number;
  accept?: string;
  hint?: string;
  initial?: string | number | boolean | null;
}

/** `[['code', 'Libellé']]` ou `['a', 'b']` → options de liste. */
export const options = (items: (string | [string, string])[]) =>
  items.map((i) => (Array.isArray(i) ? { value: i[0], label: i[1] } : { value: i, label: i }));

export const range = (min: number, max: number) =>
  options(Array.from({ length: max - min + 1 }, (_, i) => String(min + i)));

type Values = Record<string, string | boolean | File | null>;

const start = (fields: FieldSpec[]): Values =>
  Object.fromEntries(
    fields.map((f) => [
      f.name,
      f.type === 'checkbox' ? Boolean(f.initial) : f.type === 'file' ? null : String(f.initial ?? ''),
    ]),
  );

/** Corps de la requête : champs vides omis (ou `null` s'ils avaient une valeur), fichier → multipart. */
export function buildBody(fields: FieldSpec[], values: Values): Record<string, unknown> | FormData {
  const body: Record<string, unknown> = {};
  for (const f of fields) {
    const v = values[f.name];
    if (f.type === 'checkbox' || f.type === 'file') {
      if (v !== null) body[f.name] = v;
    } else if (String(v ?? '').trim() === '') {
      if (f.initial !== undefined && f.initial !== null && f.initial !== '') body[f.name] = null;
    } else if (f.type === 'lines') {
      body[f.name] = String(v)
        .split('\n')
        .map((s) => s.trim())
        .filter(Boolean);
    } else {
      body[f.name] = f.type === 'number' || (f.type === 'select' && f.max !== undefined) ? Number(v) : v;
    }
  }
  if (!fields.some((f) => f.type === 'file')) return body;
  const form = new FormData();
  for (const [k, v] of Object.entries(body)) {
    if (v !== null) form.append(k, v instanceof File ? v : String(v));
  }
  return form;
}

export function FormDialog({
  title,
  fields,
  submit,
  onDone,
  onClose,
  success = 'Enregistré.',
  confirmLabel = 'Enregistrer',
  intro,
}: {
  title: string;
  fields: FieldSpec[];
  submit: (body: Record<string, unknown> | FormData) => Promise<unknown>;
  onDone?: (result: unknown) => unknown;
  onClose: () => void;
  success?: string;
  confirmLabel?: string;
  intro?: ReactNode;
}) {
  const [values, setValues] = useState<Values>(() => start(fields));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const toast = useToast();
  const set = (name: string, v: string | boolean | File | null) =>
    setValues((all) => ({ ...all, [name]: v }));

  async function send(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const result = await submit(buildBody(fields, values));
      toast.show('success', success);
      await onDone?.(result);
      onClose();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : String(err));
      setBusy(false);
    }
  }

  return (
    <Modal open title={title} onClose={onClose}>
      <form onSubmit={(e) => void send(e)} className="space-y-4">
        {intro && <div className="text-sm text-fg-muted">{intro}</div>}
        {fields.map((f) => {
          const id = `f-${f.name}`;
          const value = values[f.name];
          if (f.type === 'checkbox')
            return (
              <label key={f.name} className="flex items-center gap-2 text-sm text-fg">
                <input
                  type="checkbox"
                  checked={Boolean(value)}
                  onChange={(e) => set(f.name, e.target.checked)}
                />
                {f.label}
              </label>
            );
          return (
            <Field key={f.name} label={f.required ? `${f.label} *` : f.label} htmlFor={id} hint={f.hint}>
              {f.type === 'select' ? (
                <Select
                  id={id}
                  required={f.required}
                  value={String(value)}
                  onChange={(e) => set(f.name, e.target.value)}
                >
                  <option value="">Choisir…</option>
                  {f.options?.map((o) => (
                    <option key={o.value} value={o.value}>
                      {o.label}
                    </option>
                  ))}
                </Select>
              ) : f.type === 'textarea' || f.type === 'lines' ? (
                <textarea
                  id={id}
                  required={f.required}
                  minLength={f.minLength}
                  rows={3}
                  value={String(value)}
                  onChange={(e) => set(f.name, e.target.value)}
                  className="w-full rounded-[var(--radius-control)] border border-line bg-canvas/60 px-3 py-2 text-sm text-fg focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary/30"
                />
              ) : f.type === 'file' ? (
                <input
                  id={id}
                  type="file"
                  required={f.required}
                  accept={f.accept}
                  onChange={(e) => set(f.name, e.target.files?.[0] ?? null)}
                  className="block w-full text-sm text-fg-muted"
                />
              ) : (
                <Input
                  id={id}
                  type={f.type ?? 'text'}
                  required={f.required}
                  min={f.min}
                  max={f.max}
                  step={f.step}
                  minLength={f.minLength}
                  value={String(value)}
                  onChange={(e) => set(f.name, e.target.value)}
                />
              )}
            </Field>
          );
        })}
        {error && (
          <p role="alert" className="text-sm text-danger">
            {error}
          </p>
        )}
        <div className="flex justify-end gap-2">
          <Button variant="ghost" onClick={onClose} disabled={busy}>
            Annuler
          </Button>
          <Button type="submit" variant="primary" loading={busy}>
            {confirmLabel}
          </Button>
        </div>
      </form>
    </Modal>
  );
}

/** Bouton qui ouvre un formulaire. */
export function FormButton({
  children,
  variant = 'primary',
  size,
  icon,
  className,
  ...form
}: Omit<Parameters<typeof FormDialog>[0], 'onClose'> & {
  children: ReactNode;
  variant?: ButtonProps['variant'];
  size?: ButtonProps['size'];
  icon?: ReactNode;
  className?: string;
}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button variant={variant} size={size} icon={icon} className={className} onClick={() => setOpen(true)}>
        {children}
      </Button>
      {open && <FormDialog {...form} onClose={() => setOpen(false)} />}
    </>
  );
}
