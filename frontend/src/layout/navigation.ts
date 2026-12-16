/**
 * Carte de navigation QAIROS — source unique pour la sidebar, le fil d'Ariane et la recherche.
 * `available` = module dont le back-end Core est terminé et dont l'écran est branché sur de vraies données.
 * `soon` = module non terminé : page d'information, jamais de données simulées.
 */
import {
  BadgeCheck,
  Bell,
  Boxes,
  Bot,
  ClipboardCheck,
  Clock3,
  FileBarChart,
  Gauge,
  KeyRound,
  Layers,
  ListChecks,
  Network,
  ScrollText,
  ShieldAlert,
  ShieldCheck,
  Swords,
  Users,
  Workflow,
  Wrench,
  type LucideIcon,
} from 'lucide-react';

export type DevStatus = 'soon' | 'available';

export interface NavItem {
  key: string;
  label: string;
  path: string;
  icon: LucideIcon;
  status: DevStatus;
  summary?: string;
  /** Ce qui sera disponible (pages « bientôt »). */
  features?: string[];
  /** Pourquoi ce n'est pas encore disponible. */
  blocker?: string;
  permission?: string;
}

export interface NavSection {
  title: string;
  items: NavItem[];
}

export const navigation: NavSection[] = [
  {
    title: 'Pilotage',
    items: [
      { key: 'dashboard', label: 'Tableau de bord', path: '/dashboard', icon: Gauge, status: 'available' },
    ],
  },
  {
    title: 'Inventaire',
    items: [
      { key: 'assets', label: 'Actifs', path: '/assets', icon: Boxes, status: 'available' },
      { key: 'services', label: 'Services métier', path: '/services', icon: Layers, status: 'available' },
      { key: 'map', label: 'Cartographie', path: '/map', icon: Network, status: 'available' },
    ],
  },
  {
    title: 'Q-CLOCK',
    items: [
      { key: 'clock', label: 'Horloge quantique', path: '/quantum', icon: Clock3, status: 'available' },
      { key: 'crypto', label: 'Cryptographie (CBOM)', path: '/crypto', icon: KeyRound, status: 'available' },
    ],
  },
  {
    title: 'Risques & conformité',
    items: [
      { key: 'risks', label: 'Gestion des risques', path: '/risks', icon: ShieldAlert, status: 'available' },
      { key: 'compliance', label: 'Conformité', path: '/compliance', icon: BadgeCheck, status: 'available' },
      { key: 'audits', label: 'Audits', path: '/audits', icon: ClipboardCheck, status: 'available' },
    ],
  },
  {
    title: 'Preuves',
    items: [
      {
        key: 'ledger',
        label: 'Registre signé',
        path: '/ledger',
        icon: ScrollText,
        status: 'available',
        permission: 'ledger.verify',
      },
      {
        key: 'certificates',
        label: 'Preuves vérifiables',
        path: '/certificates',
        icon: ShieldCheck,
        status: 'available',
        permission: 'ledger.verify',
      },
    ],
  },
  {
    title: 'Plateforme',
    items: [
      {
        key: 'auditlog',
        label: 'Journal d’audit',
        path: '/audit-log',
        icon: ScrollText,
        status: 'available',
        permission: 'auditlog.read',
      },
      {
        key: 'agents',
        label: 'Agents de scan',
        path: '/agents',
        icon: Wrench,
        status: 'available',
        permission: 'agents.manage',
      },
      {
        key: 'imports',
        label: 'Imports et tâches',
        path: '/imports',
        icon: ListChecks,
        status: 'available',
        permission: 'collection.run',
      },
      {
        key: 'users',
        label: 'Utilisateurs',
        path: '/users',
        icon: Users,
        status: 'available',
        permission: 'users.manage',
      },
      {
        key: 'roles',
        label: 'Rôles et permissions',
        path: '/roles',
        icon: KeyRound,
        status: 'available',
        permission: 'roles.manage',
      },
      {
        key: 'notifications',
        label: 'Notifications',
        path: '/notifications',
        icon: Bell,
        status: 'available',
        permission: 'events.manage',
      },
    ],
  },
  {
    title: 'À venir',
    items: [
      {
        key: 'threat',
        label: 'Q-THREAT',
        path: '/q-threat',
        icon: Swords,
        status: 'soon',
        summary: 'Vulnérabilités, menaces et surface d’attaque priorisées.',
        features: [
          'Vulnérabilités (KEV, EPSS, NVD) rattachées aux actifs',
          'Surface d’attaque (Amass, SpiderFoot)',
          'Chemins d’attaque',
        ],
        blocker:
          'Le back-end des vulnérabilités est prêt ; l’importeur de surface d’attaque (M5) reste à écrire.',
      },
      {
        key: 'control',
        label: 'Q-CONTROL',
        path: '/q-control',
        icon: Workflow,
        status: 'soon',
        summary: 'Contrôles, remédiations et plans de traitement.',
        features: [
          'Plans de traitement et approbation humaine',
          'Suivi des remédiations',
          'Efficacité des contrôles',
        ],
        blocker: 'Écrans de remédiation à construire sur les routes existantes.',
      },
      {
        key: 'reporting',
        label: 'Reporting',
        path: '/reporting',
        icon: FileBarChart,
        status: 'soon',
        summary: 'Rapports de synthèse par rôle et exports.',
        features: ['Rapport PDF', 'Comparaison d’instantanés', 'Export CBOM'],
        blocker: 'Rapport JSON prêt côté Core ; mise en page et export à construire.',
      },
      {
        key: 'assistant',
        label: 'Assistants IA',
        path: '/assistant',
        icon: Bot,
        status: 'soon',
        summary: 'Assistant avec citations et agent de migration (brouillons validés par un humain).',
        features: [
          'Base de connaissances et citations (phase 4B)',
          'Analyste cybersécurité et quantique',
          'Agent de migration avec validateur',
        ],
        blocker: 'Phase 4B à 4F non commencée (validation du bilan en attente).',
      },
    ],
  },
];

export const allItems: NavItem[] = navigation.flatMap((s) => s.items);

export function findNav(pathname: string): { item: NavItem; section: NavSection } | undefined {
  for (const section of navigation) {
    const item = section.items.find((i) => pathname === i.path || pathname.startsWith(`${i.path}/`));
    if (item) return { item, section };
  }
  return undefined;
}

export function visibleSections(permissions: string[]): NavSection[] {
  return navigation
    .map((s) => ({ ...s, items: s.items.filter((i) => !i.permission || permissions.includes(i.permission)) }))
    .filter((s) => s.items.length > 0);
}
