/** Types des réponses du Core (sous-ensemble utilisé par l'interface ; source : contracts/openapi-core.yaml). */
export type Role = 'admin' | 'rssi' | 'analyst' | 'auditor' | 'executive' | 'ai_service';

export interface CurrentUser {
  id: string;
  org_id: string;
  email: string;
  full_name: string;
  role: Role;
  is_active: boolean;
  permissions: string[];
  is_consultant?: boolean;
  is_platform_admin?: boolean;
  organization: { id: string; name: string; slug: string };
}

export const ROLE_LABEL: Record<Role, string> = {
  admin: 'Pilote plateforme',
  rssi: 'RSSI',
  analyst: 'Analyse cyber',
  auditor: 'Audit & assurance',
  executive: 'Direction',
  ai_service: 'Service IA',
};

export interface Asset {
  id: string;
  name: string;
  type: string;
  hostname: string | null;
  ip: string | null;
  fqdn: string | null;
  owner: string | null;
  criticality: number;
  dgssi_level: number;
  internet_exposed: boolean;
  archived: boolean;
  x_years: number | null;
}

export interface BusinessService {
  id: string;
  name: string;
  description: string | null;
  dgssi_level: number;
  confidentiality_years: number;
}

export interface Assessment {
  asset_id: string;
  asset_name: string | null;
  vulnerable: boolean;
  x_years: number;
  y_years: number;
  y_source: string;
  p_exposure: number;
  d_star_years: number | null;
  deadline_date: string | null;
  late: boolean;
  state: string;
  priority_score: number;
  computed_at: string;
}

export interface CryptoAsset {
  id: string;
  asset_id: string | null;
  target: string;
  port: number | null;
  protocol: string;
  algorithm: string;
  key_size: number | null;
  curve: string | null;
  usage: string;
  quantum_vulnerable: boolean;
  pqc_status: string;
  classical_weakness: string | null;
  last_seen: string;
}

export interface Risk {
  id: string;
  title: string;
  likelihood: number;
  impact: number;
  level: number;
  band: string;
  description: string | null;
  treatment: string | null;
  residual_likelihood: number | null;
  residual_impact: number | null;
  residual_level: number | null;
  residual_band: string | null;
  status: string;
  source: string;
  review_date: string | null;
}

export interface Block {
  id: string;
  index: number;
  prev_hash: string;
  merkle_root: string;
  block_hash: string;
  key_id: string;
  algorithm: string;
  entries_count: number;
  created_at: string;
}

export interface Mission {
  id: string;
  name: string;
  template: string;
  campaign: string;
  status: string;
  completed_at: string | null;
}

export interface Dashboard {
  role: string;
  generated_at: string;
  sections: Record<string, Record<string, unknown>>;
}

export interface LedgerVerify {
  ok: boolean;
  blocks?: number;
  entries?: number;
  first_invalid?: { block_index: number | null; reason: string } | null;
  warnings?: string[];
}
