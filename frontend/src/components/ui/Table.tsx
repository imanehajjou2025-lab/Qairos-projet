import type { ReactNode, TdHTMLAttributes, ThHTMLAttributes } from 'react';

/** Tableau : défilement horizontal LOCAL uniquement si nécessaire (IC-10.D). */
export function Table({ children, label }: { children: ReactNode; label: string }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[640px] border-collapse text-sm" aria-label={label}>
        {children}
      </table>
    </div>
  );
}

export function Th({ children, className = '', ...rest }: ThHTMLAttributes<HTMLTableCellElement>) {
  return (
    <th
      {...rest}
      className={`border-b border-line bg-surface-2/60 px-4 py-2.5 text-left text-[11px] font-semibold tracking-wider whitespace-nowrap text-fg-subtle uppercase ${className}`}
    >
      {children}
    </th>
  );
}

export function Td({ children, className = '', ...rest }: TdHTMLAttributes<HTMLTableCellElement>) {
  return (
    <td {...rest} className={`border-b border-line/70 px-4 py-3 align-middle text-fg ${className}`}>
      {children}
    </td>
  );
}

export function Tr({
  children,
  onClick,
  selected = false,
}: {
  children: ReactNode;
  onClick?: () => void;
  selected?: boolean;
}) {
  return (
    <tr
      onClick={onClick}
      className={`transition-colors ${onClick ? 'cursor-pointer hover:bg-surface-2/70' : ''} ${selected ? 'bg-primary/8' : ''}`}
    >
      {children}
    </tr>
  );
}
