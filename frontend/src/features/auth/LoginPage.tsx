import { useState, type FormEvent } from 'react';
import { Navigate, useLocation, useNavigate } from 'react-router-dom';
import {
  ArrowRight,
  Clock3,
  Eye,
  EyeOff,
  KeyRound,
  Lock,
  LogIn,
  Mail,
  ScrollText,
  ShieldAlert,
  ShieldCheck,
} from 'lucide-react';
import { useAuth } from './AuthContext';
import { ApiError } from '../../services/api';
import { Button } from '../../components/ui/Button';
import { Field, Input } from '../../components/ui/Form';
import { Logo } from '../../layout/Logo';

/* ------------------------------------------------------------------ fond : réseau de corrélation */
/** Générateur pseudo-aléatoire déterministe : le fond est identique à chaque affichage. */
function seeded(seed: number) {
  let s = seed;
  return () => {
    s = (s * 1664525 + 1013904223) % 4294967296;
    return s / 4294967296;
  };
}

type Pt = { x: number; y: number; r: number; color: string; delay: number };
const NODES: Pt[] = (() => {
  const r = seeded(20261117);
  return Array.from({ length: 46 }, (_, i) => ({
    x: Math.round(r() * 1200),
    y: Math.round(r() * 800),
    r: 2 + r() * 3.2,
    color: i % 5 === 0 ? '#159A91' : i % 7 === 0 ? '#7F8EA6' : '#4F7CB8',
    delay: r() * 6,
  }));
})();

const LINKS = (() => {
  const out: { a: number; b: number; d: number }[] = [];
  for (let i = 0; i < NODES.length; i++)
    for (let j = i + 1; j < NODES.length; j++) {
      const a = NODES[i] as Pt;
      const b = NODES[j] as Pt;
      const d = Math.hypot(a.x - b.x, a.y - b.y);
      if (d < 210) out.push({ a: i, b: j, d });
    }
  return out;
})();

function Backdrop() {
  return (
    <div className="pointer-events-none absolute inset-0 overflow-hidden" aria-hidden>
      <style>{`
        @keyframes lg-twinkle { 0%,100% { opacity: .25; } 50% { opacity: 1; } }
        @keyframes lg-drift { 0%,100% { transform: translate(0,0); } 50% { transform: translate(18px,-14px); } }
        @keyframes lg-scan { from { transform: translateY(-30%); } to { transform: translateY(130%); } }
        .lg-node { animation: lg-twinkle 5s ease-in-out infinite; }
        .lg-net { animation: lg-drift 22s ease-in-out infinite; }
        .lg-scan { animation: lg-scan 11s linear infinite; }
        @media (prefers-reduced-motion: reduce) { .lg-node, .lg-net, .lg-scan { animation: none; } }
      `}</style>
      {/* dégradé de fond */}
      <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_18%_8%,rgb(23_59_112/0.16)_0%,transparent_52%),radial-gradient(ellipse_at_88%_92%,rgb(21_154_145/0.18)_0%,transparent_48%)]" />
      {/* grille technique */}
      <div
        className="absolute inset-0 opacity-[0.07]"
        style={{
          backgroundImage:
            'linear-gradient(var(--qairos-fg) 1px, transparent 1px), linear-gradient(90deg, var(--qairos-fg) 1px, transparent 1px)',
          backgroundSize: '56px 56px',
          maskImage: 'radial-gradient(ellipse at center, #000 30%, transparent 75%)',
        }}
      />
      {/* réseau de corrélation : fichiers, IOC, techniques */}
      <svg
        className="lg-net absolute inset-0 size-full"
        viewBox="0 0 1200 800"
        preserveAspectRatio="xMidYMid slice"
        role="presentation"
      >
        {LINKS.map((l) => (
          <line
            key={`${l.a}-${l.b}`}
            x1={(NODES[l.a] as Pt).x}
            y1={(NODES[l.a] as Pt).y}
            x2={(NODES[l.b] as Pt).x}
            y2={(NODES[l.b] as Pt).y}
            stroke="#173B70"
            strokeOpacity={0.05 + (1 - l.d / 210) * 0.28}
            strokeWidth="1"
          />
        ))}
        {NODES.map((n, i) => (
          <g key={i} className="lg-node" style={{ animationDelay: `${n.delay}s` }}>
            <circle cx={n.x} cy={n.y} r={n.r * 3.4} fill={n.color} fillOpacity="0.1" />
            <circle cx={n.x} cy={n.y} r={n.r} fill={n.color} />
          </g>
        ))}
      </svg>
      {/* balayage lumineux */}
      <div className="lg-scan absolute inset-x-0 top-0 h-40 bg-gradient-to-b from-transparent via-accent/[0.10] to-transparent" />
    </div>
  );
}

/* ------------------------------------------------------------------ contenu */
const PARCOURS = ['Actifs', 'Exposition', 'Risques', 'Q-CLOCK', 'Preuves'];

const CAPABILITIES = [
  {
    icon: ShieldAlert,
    title: 'Où suis-je exposé ?',
    text: 'Actifs, vulnérabilités, risques et contrôles reliés dans un même outil.',
  },
  {
    icon: Clock3,
    title: 'Quand serai-je exposé ?',
    text: 'Q-CLOCK calcule l’échéance de migration vers la cryptographie post-quantique.',
  },
  {
    icon: ShieldCheck,
    title: 'Conformité',
    text: 'ISO 27001, NIST CSF, lois 05-20 et 09-08 : écarts et préparation d’audit.',
  },
  {
    icon: ScrollText,
    title: 'Preuves infalsifiables',
    text: 'Registre signé ML-DSA, ancrage externe et certificats vérifiables par un tiers.',
  },
];

export function LoginPage() {
  const { user, login, bootError } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [show, setShow] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to="/dashboard" replace />;
  const from = (location.state as { from?: string } | null)?.from ?? '/dashboard';

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(email, password);
      navigate(from, { replace: true });
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err
          : new ApiError({ status: 0, code: 'client.error', title: 'Erreur', detail: String(err) }),
      );
    } finally {
      setBusy(false);
    }
  };

  const shownError = error ?? bootError;

  return (
    <div className="relative min-h-full overflow-hidden bg-canvas">
      <Backdrop />

      <div className="relative mx-auto flex min-h-full max-w-6xl flex-col justify-center px-5 py-6 lg:px-8">
        <div className="grid items-center gap-10 py-2 lg:grid-cols-[1.15fr_1fr] lg:gap-14">
          {/* ----- présentation de la plateforme ----- */}
          <section className="order-2 lg:order-1">
            <h2 className="max-w-xl text-3xl leading-tight font-bold tracking-tight text-fg sm:text-4xl">
              Voir le risque d’aujourd’hui,{' '}
              <span className="bg-[linear-gradient(90deg,#173B70,#159A91)] bg-clip-text text-transparent">
                anticiper celui de demain
              </span>
            </h2>
            <p className="mt-3 max-w-xl text-sm leading-relaxed text-fg-muted">
              QAIROS relie vos actifs, leur exposition, vos risques et vos obligations réglementaires, puis
              ajoute le temps : la date limite pour migrer vers la cryptographie post-quantique, avec des
              preuves vérifiables.
            </p>

            {/* parcours */}
            <ol className="mt-5 flex flex-wrap items-center gap-x-1.5 gap-y-2 text-[11px] font-medium">
              {PARCOURS.map((p, i) => (
                <li key={p} className="flex items-center gap-1.5">
                  <span className="rounded-full border border-accent/40 bg-accent/10 px-2.5 py-1 text-fg shadow-[0_0_12px_-6px_var(--color-accent)]">
                    {p}
                  </span>
                  {i < PARCOURS.length - 1 && <ArrowRight className="size-3.5 text-accent" aria-hidden />}
                </li>
              ))}
            </ol>

            {/* capacités */}
            <ul className="fx-stagger mt-6 hidden gap-3 sm:grid sm:grid-cols-2">
              {CAPABILITIES.map(({ icon: Icon, title, text }) => (
                <li
                  key={title}
                  className="fx-card rounded-2xl border border-line bg-surface/60 p-3.5 backdrop-blur-sm transition duration-300 hover:-translate-y-1"
                >
                  <span className="mb-2 flex size-9 items-center justify-center rounded-xl bg-primary/10 text-primary">
                    <Icon className="size-5" aria-hidden />
                  </span>
                  <p className="text-sm font-semibold text-fg">{title}</p>
                  <p className="mt-1 text-xs leading-relaxed text-fg-muted">{text}</p>
                </li>
              ))}
            </ul>
          </section>

          {/* ----- connexion ----- */}
          <section className="order-1 lg:order-2">
            {/* Logo officiel complet, au-dessus de la connexion */}
            <div className="mx-auto flex w-full max-w-md justify-center">
              <Logo variant="full" className="w-full max-w-[380px]" />
            </div>
            <form
              onSubmit={submit}
              className="fx-modal relative mx-auto mt-3 w-full max-w-md overflow-hidden rounded-3xl border border-accent/45 bg-surface/90 p-8 shadow-[0_0_0_1px_rgb(21_154_145/0.1),0_0_46px_-12px_rgb(21_154_145/0.55),0_24px_60px_-28px_rgb(23_59_112/0.55)] backdrop-blur-md"
              noValidate
            >
              <div className="bg-signature absolute inset-x-8 top-0 h-px opacity-90" aria-hidden />
              <div className="mb-6 flex items-center gap-4">
                <span className="flex size-12 shrink-0 items-center justify-center rounded-2xl bg-primary/10 text-primary">
                  <ShieldCheck className="size-6" aria-hidden />
                </span>
                <div>
                  <h1 className="text-xl font-bold text-fg">Connexion</h1>
                  <p className="text-sm text-fg-muted">Accédez à votre espace QAIROS</p>
                </div>
              </div>

              <div className="space-y-4">
                <Field label="Adresse e-mail" htmlFor="email">
                  <div className="relative">
                    <Mail
                      className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-fg-subtle"
                      aria-hidden
                    />
                    <Input
                      id="email"
                      type="email"
                      autoComplete="username"
                      className="pl-10"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      required
                      autoFocus
                    />
                  </div>
                </Field>
                <Field label="Mot de passe" htmlFor="password">
                  <div className="relative">
                    <KeyRound
                      className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-fg-subtle"
                      aria-hidden
                    />
                    <Input
                      id="password"
                      type={show ? 'text' : 'password'}
                      autoComplete="current-password"
                      className="pr-10 pl-10"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      required
                    />
                    <button
                      type="button"
                      onClick={() => setShow((v) => !v)}
                      aria-label={show ? 'Masquer le mot de passe' : 'Afficher le mot de passe'}
                      className="absolute top-1/2 right-2.5 -translate-y-1/2 rounded p-1 text-fg-subtle hover:text-fg"
                    >
                      {show ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
                    </button>
                  </div>
                </Field>
              </div>

              {shownError && (
                <div
                  role="alert"
                  className="mt-4 rounded-lg border border-danger/40 bg-danger/10 px-3 py-2.5 text-sm text-danger"
                >
                  <p className="font-semibold">{shownError.title}</p>
                  <p className="text-xs opacity-90">{shownError.detail}</p>
                </div>
              )}

              <Button
                type="submit"
                variant="primary"
                className="mt-6 w-full"
                loading={busy}
                disabled={!email || !password}
                icon={<LogIn className="size-4" />}
              >
                Se connecter
              </Button>

              <div className="mt-6 grid grid-cols-3 gap-2 border-t border-line pt-5 text-center text-[11px] text-fg-subtle">
                <span className="flex flex-col items-center gap-1.5">
                  <Lock className="size-4 text-accent" aria-hidden />
                  Session protégée
                </span>
                <span className="flex flex-col items-center gap-1.5">
                  <KeyRound className="size-4 text-accent" aria-hidden />
                  Accès par rôle
                </span>
                <span className="flex flex-col items-center gap-1.5">
                  <ShieldCheck className="size-4 text-accent" aria-hidden />
                  Actions journalisées
                </span>
              </div>
            </form>
          </section>
        </div>
      </div>
    </div>
  );
}
