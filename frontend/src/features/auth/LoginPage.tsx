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
  Moon,
  ScrollText,
  ShieldAlert,
  ShieldCheck,
  Sun,
} from 'lucide-react';
import { useAuth } from './AuthContext';
import { ApiError } from '../../services/api';
import { Button } from '../../components/ui/Button';
import { Field, Input } from '../../components/ui/Form';
import { Logo } from '../../layout/Logo';
import { useTheme } from '../theme/ThemeContext';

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
    color: i % 5 === 0 ? '#5EEAD4' : i % 7 === 0 ? '#F5F1E8' : '#93C5FD',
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
        @keyframes lg-turn { to { transform: rotate(360deg); } }
        .lg-hand { animation: lg-turn 40s linear infinite; }
        @media (prefers-reduced-motion: reduce) { .lg-node, .lg-net, .lg-scan, .lg-hand { animation: none; } }
      `}</style>
      {/* grille technique */}
      <div
        className="absolute inset-0 opacity-[0.08]"
        style={{
          backgroundImage:
            'linear-gradient(#F5F1E8 1px, transparent 1px), linear-gradient(90deg, #F5F1E8 1px, transparent 1px)',
          backgroundSize: '48px 48px',
        }}
      />
      {/* cadran d’horloge quantique */}
      <svg
        className="absolute -right-28 -bottom-28 size-[26rem] text-[#5EEAD4] opacity-25"
        viewBox="0 0 200 200"
      >
        <circle cx="100" cy="100" r="96" fill="none" stroke="currentColor" strokeWidth="0.6" />
        <circle
          cx="100"
          cy="100"
          r="72"
          fill="none"
          stroke="currentColor"
          strokeWidth="0.6"
          strokeDasharray="2 6"
        />
        <g className="lg-hand" style={{ transformOrigin: '100px 100px' }}>
          <line x1="100" y1="100" x2="100" y2="14" stroke="currentColor" strokeWidth="1.4" />
          <circle cx="100" cy="14" r="3.5" fill="currentColor" />
        </g>
      </svg>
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
            stroke="#BFE9E4"
            strokeOpacity={0.04 + (1 - l.d / 210) * 0.22}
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
      <div className="lg-scan absolute inset-x-0 top-0 h-40 bg-gradient-to-b from-transparent via-white/[0.07] to-transparent" />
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
  const { theme, toggle } = useTheme();
  const dark = theme === 'dark';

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
    /* Page fixe : tout tient dans la hauteur visible. Le défilement ne sert que de secours (fenêtre minuscule). */
    <div className="flex h-dvh overflow-y-auto bg-canvas p-3 sm:p-5">
      <div className="m-auto grid h-full max-h-[52rem] min-h-fit w-full max-w-7xl overflow-hidden rounded-[2rem] border-4 border-[#173B70] bg-surface shadow-[0_30px_80px_-30px_rgb(23_59_112/0.6)] lg:grid-cols-2 dark:border-[#159A91]/50">
        {/* ----- moitié présentation (grands écrans) ----- */}
        <section className="relative hidden flex-col items-center justify-center overflow-hidden bg-[linear-gradient(150deg,#0E2547_0%,#173B70_45%,#0F6F73_100%)] p-8 text-center text-white lg:flex short:p-5 dark:bg-[linear-gradient(150deg,#050B18_0%,#0C1F3F_50%,#0A4A4F_100%)]">
          <Backdrop />
          <div className="relative flex w-full max-w-lg flex-col items-center">
            <h2 className="text-4xl leading-tight font-bold tracking-tight text-balance short:text-2xl">
              Voir le risque d’aujourd’hui,{' '}
              <span className="bg-[linear-gradient(90deg,#93C5FD,#5EEAD4)] bg-clip-text text-transparent">
                anticiper celui de demain
              </span>
            </h2>
            <p className="mt-4 max-w-md text-sm leading-relaxed text-balance text-white/80 short:mt-2 short:text-xs tiny:hidden">
              QAIROS relie vos actifs, leurs risques et vos obligations, puis ajoute le temps : la date limite
              pour migrer vers la cryptographie post-quantique.
            </p>

            {/* parcours */}
            <ol className="mt-6 flex flex-wrap items-center justify-center gap-x-1.5 gap-y-2 text-[11px] font-medium short:mt-3">
              {PARCOURS.map((p, i) => (
                <li key={p} className="flex items-center gap-1.5">
                  <span className="rounded-full border border-white/30 bg-white/10 px-2.5 py-1">{p}</span>
                  {i < PARCOURS.length - 1 && <ArrowRight className="size-3.5 text-[#5EEAD4]" aria-hidden />}
                </li>
              ))}
            </ol>

            {/* capacités */}
            <ul className="fx-stagger mt-7 grid w-full grid-cols-2 gap-3 short:mt-4 short:gap-2">
              {CAPABILITIES.map(({ icon: Icon, title, text }) => (
                <li
                  key={title}
                  className="flex flex-col items-center rounded-2xl border border-white/20 bg-white/10 p-4 backdrop-blur-sm transition duration-300 hover:-translate-y-1 hover:border-[#5EEAD4]/60 hover:bg-white/15 short:p-2.5"
                >
                  <span className="mb-2 flex size-9 items-center justify-center rounded-xl bg-[#5EEAD4]/15 text-[#5EEAD4] short:mb-1 short:size-7">
                    <Icon className="size-5 short:size-4" aria-hidden />
                  </span>
                  <p className="text-sm font-semibold short:text-xs">{title}</p>
                  <p className="mt-1 text-xs leading-relaxed text-balance text-white/75 short:hidden">
                    {text}
                  </p>
                </li>
              ))}
            </ul>
          </div>
        </section>

        {/* ----- moitié connexion ----- */}
        <section className="relative flex flex-col items-center justify-center overflow-hidden px-6 py-10 sm:px-10 short:py-5">
          {/* halos discrets derrière le formulaire */}
          <div
            className="pointer-events-none absolute inset-0 bg-[radial-gradient(circle_at_100%_0%,rgb(21_154_145/0.12),transparent_45%),radial-gradient(circle_at_0%_100%,rgb(23_59_112/0.12),transparent_45%)]"
            aria-hidden
          />
          <button
            type="button"
            onClick={toggle}
            aria-label={dark ? 'Passer en mode jour' : 'Passer en mode nuit'}
            title={dark ? 'Mode jour' : 'Mode nuit'}
            className="absolute top-4 right-4 z-10 flex size-10 items-center justify-center rounded-full border border-line bg-surface text-fg-muted shadow-sm transition hover:scale-110 hover:border-accent hover:text-accent"
          >
            {dark ? <Sun className="size-5" aria-hidden /> : <Moon className="size-5" aria-hidden />}
          </button>

          <div className="relative w-full max-w-[22rem]">
            {/* Logo officiel complet, au-dessus de la connexion */}
            <Logo variant="full" className="mx-auto w-full max-w-[21rem] short:max-w-[18rem]" />

            <div className="mt-8 text-center short:mt-3">
              <h1 className="text-2xl font-bold text-fg short:text-lg">Connexion</h1>
              <p className="mt-1 text-sm text-fg-muted tiny:hidden">Accédez à votre espace QAIROS</p>
              <span
                className="bg-signature mx-auto mt-3 block h-1 w-12 rounded-full short:mt-2"
                aria-hidden
              />
            </div>

            <form onSubmit={submit} className="fx-modal mt-6 short:mt-3" noValidate>
              <div className="space-y-4 short:space-y-2.5">
                <Field label="Adresse e-mail" htmlFor="email">
                  <div className="relative">
                    <Mail
                      className="pointer-events-none absolute top-1/2 left-3.5 size-4 -translate-y-1/2 text-fg-subtle"
                      aria-hidden
                    />
                    <Input
                      id="email"
                      type="email"
                      autoComplete="username"
                      placeholder="nom@organisation.ma"
                      className="h-11 pl-11 short:h-9"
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
                      className="pointer-events-none absolute top-1/2 left-3.5 size-4 -translate-y-1/2 text-fg-subtle"
                      aria-hidden
                    />
                    <Input
                      id="password"
                      type={show ? 'text' : 'password'}
                      autoComplete="current-password"
                      placeholder="Votre mot de passe"
                      className="h-11 pr-11 pl-11 short:h-9"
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
                  className="mt-3 rounded-lg border border-danger/40 bg-danger/10 px-3 py-2 text-center text-sm text-danger"
                >
                  <p className="font-semibold">{shownError.title}</p>
                  <p className="text-xs opacity-90">{shownError.detail}</p>
                </div>
              )}

              <Button
                type="submit"
                variant="primary"
                className="mt-6 h-11 w-full justify-center rounded-xl short:mt-3 short:h-9"
                loading={busy}
                disabled={!email || !password}
                icon={<LogIn className="size-4" />}
              >
                Se connecter
              </Button>

              <div className="mt-6 grid grid-cols-3 gap-2 border-t border-line pt-4 text-center text-[11px] text-fg-subtle short:mt-3 short:pt-2 tiny:hidden">
                <span className="flex flex-col items-center gap-1.5 short:gap-0.5">
                  <Lock className="size-4 text-accent" aria-hidden />
                  Session protégée
                </span>
                <span className="flex flex-col items-center gap-1.5 short:gap-0.5">
                  <KeyRound className="size-4 text-accent" aria-hidden />
                  Accès par rôle
                </span>
                <span className="flex flex-col items-center gap-1.5 short:gap-0.5">
                  <ShieldCheck className="size-4 text-accent" aria-hidden />
                  Actions journalisées
                </span>
              </div>
            </form>
          </div>
        </section>
      </div>
    </div>
  );
}
