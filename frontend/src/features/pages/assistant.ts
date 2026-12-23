/** Types et petits outils de l'écran Assistant (réponses du Core, `contracts/openapi-core.yaml`). */
export interface Citation {
  document_id: string;
  title: string;
  section: string | null;
  page: number | null;
  excerpt: string;
  derived?: boolean;
}

export interface Recommendation {
  title: string;
  rationale?: string;
  priority?: string;
}

export interface Analysis {
  id: string;
  status: string;
  answer: string;
  recommendations: Recommendation[];
  missing_info: string[];
  confidence: string | null;
  limits: string | null;
  citations: Citation[];
  verification: Record<string, unknown>;
  model: string | null;
}

export interface Message {
  id: string;
  role: string;
  content: string;
  intent: string | null;
  analysis_id: string | null;
  created_at: string;
}

export interface Conversation {
  id: string;
  title: string;
  updated_at: string;
}

export interface PlanStep {
  order: number;
  asset_id: string;
  target_algorithm: string;
  planned_start?: string | null;
  planned_end?: string | null;
  validation: { ok: boolean; errors: string[]; warnings: string[] };
}

export interface Plan {
  id: string;
  status: string;
  steps: PlanStep[];
  missing_info: string[];
  confidence: string | null;
  decision_note: string | null;
  created_at: string;
}

/**
 * Le modèle produit du JSON : pendant le flux, seul le texte du champ `answer` déjà reçu est montré.
 * Aperçu non vérifié ; la réponse qui fait foi est celle de l'événement `result`.
 */
export function partialAnswer(raw: string): string {
  const m = /"answer"\s*:\s*"((?:[^"\\]|\\.)*)/.exec(raw);
  if (!m) return '';
  try {
    return JSON.parse(`"${(m[1] ?? '').replace(/\\u[0-9a-fA-F]{0,3}$/, '')}"`) as string;
  } catch {
    return m[1] ?? '';
  }
}
