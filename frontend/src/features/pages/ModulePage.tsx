import { Clock } from 'lucide-react';
import { PageHeader } from '../../components/ui/PageHeader';
import { Card, CardHeader } from '../../components/ui/Card';
import { SoonBadge } from '../../components/ui/Badge';
import type { NavItem } from '../../layout/navigation';

/** Module non terminé : information honnête (contenu prévu, blocage), jamais de données simulées. */
export function ModulePage({ item }: { item: NavItem }) {
  const Icon = item.icon;
  return (
    <>
      <PageHeader
        icon={<Icon className="size-7" />}
        title={item.label}
        description={item.summary}
        badges={<SoonBadge />}
      />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader title="Ce qui sera disponible" />
          <ul className="space-y-2 px-5 py-4 text-sm text-fg-muted">
            {item.features?.map((f) => (
              <li key={f} className="flex gap-2">
                <span className="mt-1.5 size-1.5 shrink-0 rounded-full bg-signature" aria-hidden />
                {f}
              </li>
            ))}
          </ul>
        </Card>
        <Card>
          <CardHeader title="État d’avancement" />
          <div className="flex gap-3 px-5 py-4 text-sm text-fg-muted">
            <Clock className="mt-0.5 size-4 shrink-0 text-warning" aria-hidden />
            <p>{item.blocker ?? 'Module planifié.'}</p>
          </div>
        </Card>
      </div>
    </>
  );
}
