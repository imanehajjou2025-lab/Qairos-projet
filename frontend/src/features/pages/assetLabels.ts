import { AppWindow, Cloud, Cpu, Factory, Network, Server } from 'lucide-react';

export const TYPE_LABEL: Record<string, string> = {
  it: 'IT',
  cloud: 'Cloud',
  ot: 'OT',
  iot: 'IoT',
  app: 'Application',
  network: 'Réseau',
};

export const TYPE_ICON: Record<string, typeof Server> = {
  it: Server,
  cloud: Cloud,
  ot: Factory,
  iot: Cpu,
  app: AppWindow,
  network: Network,
};
