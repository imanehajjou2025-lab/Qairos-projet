import { Bot } from 'lucide-react';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { Boxes } from 'lucide-react';
import { KpiCard } from './blocks/KpiCard';
import { Async } from './ui/Async';
import { BandBadge, PqcBadge, bandKey } from './ui/Badge';
import { ApiError } from '../services/api';
import { ModulePage } from '../features/pages/ModulePage';
import { RequirePermission } from '../features/auth/guards';
import { AuthProvider } from '../features/auth/AuthContext';

const state = (over: object) => ({
  data: undefined,
  error: null,
  loading: false,
  updatedAt: null,
  stale: false,
  reload: async () => undefined,
  ...over,
});

describe('composants', () => {
  it('le risque est toujours indiqué par un libellé, pas par la couleur seule', () => {
    render(
      <>
        <BandBadge band="critical" />
        <PqcBadge status="vulnerable" />
        <PqcBadge status="hybrid" />
      </>,
    );
    expect(screen.getByText('Critique')).toBeInTheDocument();
    expect(screen.getByText('Vulnérable')).toBeInTheDocument();
    expect(screen.getByText('Hybride')).toBeInTheDocument();
  });

  it('normalise les niveaux du Core (libellés français et entiers 1 à 4)', () => {
    expect(bandKey('élevé')).toBe('high');
    expect(bandKey('critique')).toBe('critical');
    expect(bandKey(4)).toBe('critical');
    expect(bandKey('1')).toBe('low');
    expect(bandKey('inconnu')).toBeNull();
    render(<BandBadge band="élevé" />);
    expect(screen.getByText('Élevé')).toBeInTheDocument();
  });

  it('KpiCard affiche libellé, valeur et indication', () => {
    render(<KpiCard label="Actifs" value={8} hint="5 exposés" icon={<Boxes />} />);
    expect(screen.getByText('Actifs')).toBeInTheDocument();
    expect(screen.getByText('8')).toBeInTheDocument();
    expect(screen.getByText('5 exposés')).toBeInTheDocument();
  });

  it('Async : erreur claire quand le Core est indisponible et que rien n’est connu', () => {
    const error = new ApiError({
      status: 0,
      code: 'network.unreachable',
      title: 'Core indisponible',
      detail: 'Impossible de joindre',
    });
    render(<Async state={state({ error })}>{() => <p>données</p>}</Async>);
    expect(screen.getByRole('alert')).toHaveTextContent('Core indisponible');
    expect(screen.queryByText('données')).toBeNull();
  });

  it('Async : conserve les dernières valeurs connues et le dit', () => {
    const error = new ApiError({
      status: 0,
      code: 'network.unreachable',
      title: 'Core indisponible',
      detail: 'x',
    });
    render(
      <Async state={state({ data: 42, error, stale: true, updatedAt: new Date() })}>
        {(d) => <p>valeur {d}</p>}
      </Async>,
    );
    expect(screen.getByText('valeur 42')).toBeInTheDocument();
    expect(screen.getByText(/Dernières valeurs connues/)).toBeInTheDocument();
  });

  it('page « bientôt » : explique l’état sans aucune donnée simulée', () => {
    const item = {
      key: 'demo',
      label: 'Module',
      path: '/demo',
      icon: Bot,
      status: 'soon' as const,
      blocker: 'Raison du blocage',
    };
    render(
      <MemoryRouter>
        <ModulePage item={item} />
      </MemoryRouter>,
    );
    expect(screen.getByText('Bientôt disponible')).toBeInTheDocument();
    expect(screen.getByText(/Raison du blocage/)).toBeInTheDocument();
  });

  it('garde de permission : accès refusé sans la permission', () => {
    render(
      <MemoryRouter>
        <AuthProvider>
          <RequirePermission permission="ledger.seal">
            <p>secret</p>
          </RequirePermission>
        </AuthProvider>
      </MemoryRouter>,
    );
    expect(screen.getByText('Accès non autorisé')).toBeInTheDocument();
    expect(screen.queryByText('secret')).toBeNull();
  });
});

describe('mode nuit', () => {
  it('bascule le thème, le mémorise et l’applique sur <html>', async () => {
    const { ThemeProvider, useTheme } = await import('../features/theme/ThemeContext');
    const { fireEvent } = await import('@testing-library/react');
    function Probe() {
      const { theme, toggle } = useTheme();
      return <button onClick={toggle}>{theme}</button>;
    }
    render(
      <ThemeProvider>
        <Probe />
      </ThemeProvider>,
    );
    expect(document.documentElement.dataset.theme).toBe('light');
    fireEvent.click(screen.getByRole('button'));
    expect(document.documentElement.dataset.theme).toBe('dark');
    expect(localStorage.getItem('qairos.theme')).toBe('dark');
  });
});
