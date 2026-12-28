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
  BookOpen,
  ClipboardCheck,
  Clock3,
  FileBarChart,
  FileCheck2,
  FolderKanban,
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
  /** Rang dans la démarche d’étude ; absent pour les outils transverses. */
  step?: number;
  items: NavItem[];
}

export const navigation: NavSection[] = [
  {
    title: 'Pilotage',
    items: [
      {
        key: 'journey',
        label: 'Parcours de l’étude',
        path: '/parcours',
        icon: FolderKanban,
        status: 'available',
      },
      { key: 'dashboard', label: 'Tableau de bord', path: '/dashboard', icon: Gauge, status: 'available' },
    ],
  },
  {
    title: 'Équipe',
    step: 1,
    items: [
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
    ],
  },
  {
    title: 'Inventaire',
    step: 2,
    items: [
      { key: 'assets', label: 'Actifs', path: '/assets', icon: Boxes, status: 'available' },
      { key: 'services', label: 'Services métier', path: '/services', icon: Layers, status: 'available' },
      { key: 'map', label: 'Cartographie', path: '/map', icon: Network, status: 'available' },
    ],
  },
  {
    title: 'Collecte',
    step: 3,
    items: [
      { key: 'crypto', label: 'Cryptographie (CBOM)', path: '/crypto', icon: KeyRound, status: 'available' },
      {
        key: 'imports',
        label: 'Imports et tâches',
        path: '/imports',
        icon: ListChecks,
        status: 'available',
        permission: 'collection.run',
      },
      {
        key: 'agents',
        label: 'Agents de scan',
        path: '/agents',
        icon: Wrench,
        status: 'available',
        permission: 'agents.manage',
      },
    ],
  },
  {
    title: 'Q-CLOCK',
    step: 4,
    items: [
      { key: 'clock', label: 'Horloge quantique', path: '/quantum', icon: Clock3, status: 'available' },
    ],
  },
  {
    title: 'Q-THREAT',
    step: 5,
    items: [
      { key: 'threat', label: 'Menaces et exposition', path: '/q-threat', icon: Swords, status: 'available' },
    ],
  },
  {
    title: 'Risques & conformité',
    step: 6,
    items: [
      { key: 'risks', label: 'Gestion des risques', path: '/risks', icon: ShieldAlert, status: 'available' },
      { key: 'compliance', label: 'Conformité', path: '/compliance', icon: BadgeCheck, status: 'available' },
      { key: 'audits', label: 'Audits', path: '/audits', icon: ClipboardCheck, status: 'available' },
    ],
  },
  {
    title: 'Q-CONTROL',
    step: 7,
    items: [
      {
        key: 'control',
        label: 'Actions correctives',
        path: '/q-control',
        icon: Workflow,
        status: 'available',
      },
    ],
  },
  {
    title: 'Preuves',
    step: 8,
    items: [
      {
        key: 'evidence',
        label: 'Preuves et fichiers',
        path: '/evidence',
        icon: FileCheck2,
        status: 'available',
        permission: 'evidence.read',
      },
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
    title: 'Rapport',
    step: 9,
    items: [
      { key: 'reporting', label: 'Reporting', path: '/reporting', icon: FileBarChart, status: 'available' },
    ],
  },
  {
    title: 'Intelligence artificielle',
    items: [
      {
        key: 'knowledge',
        label: 'Base de connaissances',
        path: '/knowledge',
        icon: BookOpen,
        status: 'available',
        permission: 'knowledge.read',
      },
      {
        key: 'assistant',
        label: 'Assistant IA',
        path: '/assistant',
        icon: Bot,
        status: 'available',
        permission: 'ai.use',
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
        key: 'notifications',
        label: 'Notifications',
        path: '/notifications',
        icon: Bell,
        status: 'available',
        permission: 'events.manage',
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
    .map((s) => ({
      ...s,
      items: s.items.filter((i) => !i.permission || permissions.includes(i.permission)),
    }))
    .filter((s) => s.items.length > 0);
}

/** Les pages visibles dans l’ordre de la démarche, pour « étape précédente / suivante ». */
export function studyFlow(permissions: string[]): { item: NavItem; step: number }[] {
  return visibleSections(permissions).flatMap((s) =>
    s.step ? s.items.map((item) => ({ item, step: s.step as number })) : [],
  );
}

/** Les quatre temps d’une étude, mêmes couleurs que le parcours du dossier. */
const PHASES = [
  { name: 'Découvrir', color: '#3f6fb5', last: 2 },
  { name: 'Collecter', color: '#159a91', last: 5 },
  { name: 'Décider', color: '#b7791f', last: 7 },
  { name: 'Prouver', color: '#7c5cd6', last: 9 },
];

export const phaseOf = (step?: number) => (step ? PHASES.find((p) => step <= p.last) : undefined);
