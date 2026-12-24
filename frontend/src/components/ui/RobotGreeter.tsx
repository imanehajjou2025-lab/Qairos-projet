import { ArrowLeft, X } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';

/**
 * Mascotte de QAIROS, reprise de celle d'ARGYX (application de l'autrice) avec la palette QAIROS :
 * illustration SVG animée. Décorative : elle n'affiche aucune donnée. Un clic ouvre l'assistant IA,
 * la croix la masque. Mouvements coupés si l'utilisateur le demande.
 */
type Pose =
  | 'enter'
  | 'greet'
  | 'point'
  | 'think'
  | 'idle'
  | 'hacker'
  | 'laugh'
  | 'wink'
  | 'inside'
  | 'doorOut'
  | 'sit'
  | 'standUp'
  | 'goIn'
  | 'window';
type Face = 'neutral' | 'happy' | 'wink' | 'smirk' | 'laugh' | 'surprise' | 'think';

const FACE_OF: Record<Pose, Face> = {
  enter: 'surprise',
  greet: 'happy',
  point: 'smirk',
  think: 'think',
  idle: 'neutral',
  hacker: 'smirk',
  laugh: 'laugh',
  wink: 'wink',
  inside: 'neutral',
  doorOut: 'happy',
  sit: 'happy',
  standUp: 'neutral',
  goIn: 'neutral',
  window: 'neutral',
};

/** `hack` : scène « hacker » (capuche, ordinateur, blague puis rire) jouée une boucle sur deux. */
type Step = { pose: Pose; ms: number; say?: string; arrow?: boolean; hack?: boolean };
const JOKE = '__JOKE__';

/** Séquence du Dashboard. */
const DASH: Step[] = [
  { pose: 'greet', ms: 4600, say: 'Bonjour ! Une question ?' },
  { pose: 'point', ms: 5400, say: 'Besoin d’aide ? L’assistant IA est là', arrow: true },
  { pose: 'think', ms: 3000, say: 'Je peux vous expliquer un risque !' },
  { pose: 'idle', ms: 1800 },
  { pose: 'idle', ms: 1500 },
  { pose: 'hacker', ms: 5800, say: JOKE, hack: true },
  { pose: 'laugh', ms: 2800, say: 'Je plaisante… hahaha !', hack: true },
  { pose: 'idle', ms: 1400 },
];

/** Page Assistant IA : accueil, puis scène « chez elle » (porte, chaise, café, fenêtre). */
const ASSIST_INTRO: Step[] = [
  { pose: 'doorOut', ms: 1700, say: 'Bienvenue sur l’assistant IA !' },
  { pose: 'think', ms: 3600, say: 'Risques, échéances, conformité : je cherche.' },
  { pose: 'laugh', ms: 3000, say: 'Mes réponses sont des brouillons, à vous de valider !' },
  { pose: 'wink', ms: 3200, say: 'Posez votre question.' },
];
const ASSIST_CYCLE: Step[] = [
  { pose: 'goIn', ms: 1500, say: 'Je vais chercher ma chaise…' },
  { pose: 'doorOut', ms: 1800, say: 'Et me voilà, avec ma chaise !' },
  { pose: 'sit', ms: 7000, say: 'Un café, et je suis à vous.' },
  { pose: 'standUp', ms: 1300 },
  { pose: 'goIn', ms: 1500 },
  { pose: 'window', ms: 6500 },
];
const ASSIST: Step[] = [...ASSIST_INTRO, ...ASSIST_CYCLE];

/** Blagues de la tenue « hacker » (une par apparition). */
const JOKES = [
  'Un ordinateur quantique entre dans un bar… et en ressort avec la clé RSA.',
  'Pourquoi RSA-2048 dort mal ? Il pense à 2035.',
  '« Récolter maintenant, déchiffrer plus tard » : même les attaquants savent patienter.',
  'Un auditeur ne dit jamais « je vous crois ». Il dit « montrez la preuve ».',
  'Pourquoi le registre est-il si calme ? Chaque bloc est signé.',
];

/* ------------------------------------------------------------------ styles */
const CSS = `
.rb-body { transform-box: view-box; transform-origin: 85px 205px; }
.rb-float { animation: rb-bob 3.4s ease-in-out infinite; }
.rb-head { transform-box: view-box; transform-origin: 85px 94px; transition: transform .5s cubic-bezier(.34,1.4,.64,1); }
.rb-face { transform: translate(var(--rb-ex, 0px), var(--rb-ey, 0px)); transition: transform .25s ease-out; }
.rb-arm { transform-box: view-box; transition: transform .7s cubic-bezier(.34,1.56,.64,1); }
.rb-armL { transform-origin: 46px 112px; transform: rotate(9deg); }
.rb-armR { transform-origin: 124px 112px; transform: rotate(-9deg); }
.rb-finger { transform: scale(0); transform-box: fill-box; transform-origin: top center; transition: transform .3s ease .3s; }
.rb-ant { transform-box: view-box; transform-origin: 85px 24px; animation: rb-ant 2.4s ease-in-out infinite; }
.rb-pulse { animation: rb-pulse 1.8s ease-in-out infinite; }
.rb-blink { transform-box: fill-box; transform-origin: center; animation: rb-blink 4.6s infinite; }
.rb-faceset { display: none; }
.rb-root[data-face='neutral'] .f-neutral, .rb-root[data-face='happy'] .f-happy, .rb-root[data-face='wink'] .f-wink,
.rb-root[data-face='smirk'] .f-smirk, .rb-root[data-face='laugh'] .f-laugh,
.rb-root[data-face='surprise'] .f-surprise, .rb-root[data-face='think'] .f-think { display: inline; }
.rb-tog { transform-box: view-box; transform: scale(0); transition: transform .5s cubic-bezier(.34,1.56,.64,1); }
.rb-hood { transform-origin: 85px 70px; }
.rb-desk { transform-origin: 85px 190px; }
.rb-bulb { transform-origin: 138px 26px; }
.rb-code { transform-origin: 85px 60px; }
.rb-shades { opacity: 0; transform: translateY(-34px); transition: transform .5s cubic-bezier(.34,1.56,.64,1), opacity .3s; }
.rb-tear { animation: rb-tear .7s ease-in infinite; }
.rb-digit { font: 700 11px ui-monospace, monospace; animation: rb-code 2.2s linear infinite; }
.rb-bubble { transform-origin: 100% 50%; animation: rb-pop .45s cubic-bezier(.34,1.56,.64,1); }
.rb-drift { animation: rb-drift 9s ease-in-out infinite; }
.rb-twinkle { animation: rb-twinkle 2.6s ease-in-out infinite; }
.rb-stand { animation: rb-stand .5s cubic-bezier(.34,1.56,.64,1); }

.rb-chairb, .rb-chairf, .rb-mug { transform-origin: 85px 190px; }
.rb-mug { transform-origin: 184px 126px; }
.rb-upper { transition: transform .6s cubic-bezier(.34,1.3,.64,1); }
.rb-hr { transition: opacity .4s ease, transform .6s cubic-bezier(.34,1.3,.64,1); }
.rb-steam { animation: rb-steam 1.8s ease-in-out infinite; }
.rb-peek { transform: translateY(52px); transition: transform .7s cubic-bezier(.34,1.4,.64,1); }
.rb-peekhand { transform-box: fill-box; transform-origin: bottom center; animation: rb-peekwave .6s ease-in-out infinite; }
.rbh-leaf { transform-box: view-box; transform-origin: 92px 320px; transition: transform .7s cubic-bezier(.4,0,.2,1); }
.rb-root[data-pose='doorOut'] .rbh-leaf, .rb-root[data-pose='sit'] .rbh-leaf, .rb-root[data-pose='standUp'] .rbh-leaf, .rb-root[data-pose='goIn'] .rbh-leaf { transform: scaleX(.16); }
.rb-root[data-pose='inside'] .rb-hr, .rb-root[data-pose='window'] .rb-hr { opacity: 0; transform: scale(.55) translateY(-8px); }
.rb-root[data-pose='doorOut'] .rb-hr { animation: rb-doorout 1.1s cubic-bezier(.34,1.3,.64,1) both; }
.rb-root[data-pose='goIn'] .rb-hr { animation: rb-gointo 1.3s ease-in forwards; }
.rb-root[data-pose='doorOut'] .rb-chairb, .rb-root[data-pose='sit'] .rb-chairb, .rb-root[data-pose='standUp'] .rb-chairb { transform: scale(1); }
.rb-root[data-pose='sit'] .rb-chairf, .rb-root[data-pose='sit'] .rb-mug { transform: scale(1); }
.rb-root[data-pose='sit'] .rb-upper { transform: translateY(16px); }
.rb-root[data-pose='sit'] .rb-armR { transform: rotate(-76deg); }
.rb-root[data-pose='sit'] .rb-armL { transform: rotate(24deg); }
.rb-root[data-pose='sit'] .rb-head { transform: rotate(-3deg); }
.rb-root[data-pose='window'] .rb-peek { transform: translateY(6px); }
.rb-root[data-pose='enter'] .rb-body { animation: rb-enter 1.15s cubic-bezier(.34,1.3,.64,1) both; }
.rb-root[data-pose='greet'] .rb-armR { animation: rb-wave .85s ease-in-out infinite; }
.rb-root[data-pose='greet'] .rb-head, .rb-root[data-pose='wink'] .rb-head { transform: rotate(4deg); }
.rb-root[data-pose='point'] .rb-armL { animation: rb-jab 1.1s ease-in-out infinite; }
.rb-root[data-pose='point'] .rb-finger { transform: scale(1); }
.rb-root[data-pose='point'] .rb-head { transform: rotate(-6deg) translateX(-3px); }
.rb-root[data-pose='point'] .rb-face { transform: translateX(-5px); }
.rb-root[data-pose='think'] .rb-head { transform: rotate(8deg); }
.rb-root[data-pose='think'] .rb-face { transform: translate(4px, -3px); }
.rb-root[data-pose='think'] .rb-bulb { transform: scale(1); animation: rb-bulb 1s ease-in-out infinite; }
.rb-root[data-hack='1'] .rb-hood, .rb-root[data-hack='1'] .rb-desk, .rb-root[data-hack='1'] .rb-code { transform: scale(1); }
.rb-root[data-hack='1'][data-pose='hacker'] .rb-shades { opacity: 1; transform: none; }
.rb-root[data-hack='1'] .rb-armL { animation: rb-type-l .24s ease-in-out infinite; }
.rb-root[data-hack='1'] .rb-armR { animation: rb-type-r .24s ease-in-out infinite; }
.rb-root[data-pose='hacker'] .rb-head { transform: rotate(3deg) translateY(2px); }
.rb-root[data-pose='laugh'] .rb-body { animation: rb-laugh .3s ease-in-out infinite; }
.rb-root[data-pose='laugh'] .rb-head { transform: rotate(-6deg) translateY(-2px); }

@keyframes rb-steam { 0% { transform: translateY(2px); opacity: 0; } 30% { opacity: .9; } 100% { transform: translateY(-12px); opacity: 0; } }
@keyframes rb-peekwave { 0%,100% { transform: rotate(-14deg); } 50% { transform: rotate(14deg); } }
@keyframes rb-doorout { from { opacity: 0; transform: scale(.55) translateY(-8px); } to { opacity: 1; transform: none; } }
@keyframes rb-gointo { from { opacity: 1; transform: none; } to { opacity: 0; transform: scale(.55) translateY(-8px); } }
@keyframes rb-bob { 0%,100% { transform: translateY(0); } 50% { transform: translateY(-5px); } }
@keyframes rb-ant { 0%,100% { transform: rotate(-7deg); } 50% { transform: rotate(7deg); } }
@keyframes rb-pulse { 0%,100% { opacity: 1; } 50% { opacity: .45; } }
@keyframes rb-blink { 0%,93%,100% { transform: scaleY(1); } 96% { transform: scaleY(.08); } }
@keyframes rb-enter { 0% { transform: translateY(-150px) scaleY(1.15) scaleX(.9); opacity: 0; } 52% { transform: translateY(0) scaleY(.76) scaleX(1.2); opacity: 1; } 74% { transform: translateY(-16px) scaleY(1.08) scaleX(.95); } 100% { transform: none; opacity: 1; } }
@keyframes rb-laugh { 0%,100% { transform: translateY(0); } 50% { transform: translateY(-5px); } }
@keyframes rb-wave { 0%,100% { transform: rotate(-154deg); } 50% { transform: rotate(-104deg); } }
@keyframes rb-jab { 0%,100% { transform: rotate(100deg); } 50% { transform: rotate(108deg); } }
@keyframes rb-type-l { 0%,100% { transform: rotate(-31deg); } 50% { transform: rotate(-24deg); } }
@keyframes rb-type-r { 0%,100% { transform: rotate(24deg); } 50% { transform: rotate(31deg); } }
@keyframes rb-bulb { 0%,100% { transform: scale(.92); } 50% { transform: scale(1.15); } }
@keyframes rb-tear { 0% { transform: translateY(0); opacity: 1; } 100% { transform: translateY(12px); opacity: 0; } }
@keyframes rb-code { 0% { transform: translateY(8px); opacity: 0; } 20% { opacity: 1; } 100% { transform: translateY(-26px); opacity: 0; } }
@keyframes rb-pop { from { opacity: 0; transform: scale(.5); } to { opacity: 1; transform: scale(1); } }
@keyframes rb-stand { from { transform: translateY(18px); } to { transform: none; } }
@keyframes rb-drift { 0%,100% { transform: translateY(0); } 50% { transform: translateY(-4px); } }
@keyframes rb-twinkle { 0%,100% { opacity: .25; transform: scale(.7) rotate(0deg); } 50% { opacity: 1; transform: scale(1.1) rotate(18deg); } }
@media (prefers-reduced-motion: reduce) {
  .rb-float, .rb-ant, .rb-pulse, .rb-blink, .rb-tear, .rb-digit, .rb-twinkle, .rb-drift, .rb-bubble,
  .rb-stand, .rb-root .rb-body, .rb-root .rb-armL, .rb-root .rb-armR, .rb-root .rb-head { animation: none !important; }
}
`;

/* ------------------------------------------------------------------ dessin de la mascotte */
const STAR = 'M12 1 L14.4 9.6 L23 12 L14.4 14.4 L12 23 L9.6 14.4 L1 12 L9.6 9.6 Z';

/** Bras articulé dessiné pendant vers le bas ; la rotation se fait autour de l'épaule (cx, 112). */
function Arm({ cx, side }: { cx: number; side: 'L' | 'R' }) {
  return (
    <g className={`rb-arm rb-arm${side}`}>
      {/* bras et avant-bras */}
      <rect x={cx - 7.5} y="106" width="15" height="30" rx="7.5" fill="url(#rb-metal)" />
      <rect x={cx - 7.5} y="106" width="15" height="30" rx="7.5" fill="url(#rb-shade-v)" opacity="0.5" />
      <circle cx={cx} cy="137" r="7.5" fill="url(#rb-violet-v)" />
      <circle cx={cx} cy="137" r="3" fill="#EBEEF8" opacity="0.85" />
      <rect x={cx - 6.5} y="139" width="13" height="25" rx="6.5" fill="url(#rb-metal)" />
      <rect x={cx - 6.5} y="139" width="13" height="25" rx="6.5" fill="url(#rb-shade-v)" opacity="0.45" />
      {/* main : simple cercle */}
      <circle cx={cx} cy="171" r="9" fill="url(#rb-metal)" />
      <circle cx={cx} cy="171" r="9" fill="url(#rb-shade-v)" opacity="0.4" />
      <path
        d={`M${cx - 4.5} 167 Q${cx} 164.5 ${cx + 4.5} 167`}
        stroke="#fff"
        strokeOpacity="0.75"
        strokeWidth="1.5"
        fill="none"
        strokeLinecap="round"
      />
    </g>
  );
}

function Robot() {
  return (
    <svg
      className="rb-float"
      width="152"
      height="192"
      viewBox="0 0 170 215"
      role="presentation"
      style={{ overflow: 'visible' }}
    >
      <defs>
        <linearGradient id="rb-metal" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#8794CB" />
          <stop offset="0.3" stopColor="#E9EEFF" />
          <stop offset="0.48" stopColor="#FFFFFF" />
          <stop offset="0.72" stopColor="#C4CDEE" />
          <stop offset="1" stopColor="#7B88C0" />
        </linearGradient>
        <linearGradient id="rb-metal-v" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#FFFFFF" />
          <stop offset="0.45" stopColor="#DDE3F8" />
          <stop offset="1" stopColor="#9AA6D8" />
        </linearGradient>
        <linearGradient id="rb-shade-v" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#fff" stopOpacity="0" />
          <stop offset="1" stopColor="#173B70" stopOpacity="0.5" />
        </linearGradient>
        <linearGradient id="rb-violet" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#173B70" />
          <stop offset="0.3" stopColor="#1F6FB0" />
          <stop offset="0.5" stopColor="#5FD4C8" />
          <stop offset="0.72" stopColor="#1F6FB0" />
          <stop offset="1" stopColor="#0F2A4F" />
        </linearGradient>
        <linearGradient id="rb-violet-v" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#5FD4C8" />
          <stop offset="0.55" stopColor="#1F5F9A" />
          <stop offset="1" stopColor="#123058" />
        </linearGradient>
        <linearGradient id="rb-visor" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#1F4D91" />
          <stop offset="1" stopColor="#0A1428" />
        </linearGradient>
        <linearGradient id="rb-rim" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#2CBDB2" />
          <stop offset="0.5" stopColor="#B8C2F0" />
          <stop offset="1" stopColor="#1F6FB0" />
        </linearGradient>
        <linearGradient id="rb-hoodg" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#1F4D91" />
          <stop offset="1" stopColor="#0D1D38" />
        </linearGradient>
        <radialGradient id="rb-eye" cx="0.38" cy="0.3" r="0.8">
          <stop offset="0" stopColor="#EFFFFD" />
          <stop offset="0.45" stopColor="#2CBDB2" />
          <stop offset="1" stopColor="#12776F" />
        </radialGradient>
        <radialGradient id="rb-bulbg" cx="0.4" cy="0.35" r="0.8">
          <stop offset="0" stopColor="#EFFFFD" />
          <stop offset="1" stopColor="#2CBDB2" />
        </radialGradient>
        <filter id="rb-glow" x="-60%" y="-60%" width="220%" height="220%">
          <feGaussianBlur stdDeviation="2.4" result="b" />
          <feMerge>
            <feMergeNode in="b" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
        <filter id="rb-soft" x="-30%" y="-30%" width="160%" height="160%">
          <feGaussianBlur stdDeviation="3.5" />
        </filter>
      </defs>

      <ellipse cx="85" cy="208" rx="46" ry="6" fill="#02040F" opacity="0.55" filter="url(#rb-soft)" />
      {/* chaise : dossier */}
      <g className="rb-tog rb-chairb">
        <rect x="44" y="106" width="82" height="62" rx="12" fill="url(#rb-violet-v)" />
        <path
          d="M54 118 H116 M54 132 H116 M54 146 H116"
          stroke="#EBEEF8"
          strokeOpacity="0.35"
          strokeWidth="2"
          strokeLinecap="round"
        />
        <rect x="46" y="160" width="7" height="46" rx="3.5" fill="#123058" />
        <rect x="117" y="160" width="7" height="46" rx="3.5" fill="#123058" />
      </g>

      <g className="rb-body">
        <g className="rb-legs">
          {/* jambes et chaussures */}
          {[0, 1].map((k) => (
            <g key={k} transform={k ? 'translate(170 0) scale(-1 1)' : undefined}>
              <rect x="65" y="156" width="15" height="34" rx="7.5" fill="url(#rb-metal)" />
              <rect x="65" y="156" width="15" height="34" rx="7.5" fill="url(#rb-shade-v)" opacity="0.5" />
              <path
                d="M58 197 C58 189 64 184 74 184 L83 184 C88 184 90 192 90 198 C90 203 86 206 80 206 L63 206 C60 206 58 202 58 197 Z"
                fill="url(#rb-violet-v)"
              />
              <path
                d="M62 190 Q72 186 84 190"
                stroke="#fff"
                strokeOpacity="0.45"
                strokeWidth="2"
                fill="none"
                strokeLinecap="round"
              />
              <rect x="58" y="202" width="32" height="5" rx="2.5" fill="#EBEEF8" />
              <rect x="64" y="196" width="18" height="2.4" rx="1.2" fill="#2CBDB2" />
            </g>
          ))}
        </g>
        <g className="rb-upper">
          {/* bras gauche (désigne l'assistant) */}
          <Arm cx={46} side="L" />

          {/* torse */}
          <path
            d="M50 110 C50 98 62 93 85 93 C108 93 120 98 120 110 L117 143 C116 155 104 162 85 162 C66 162 54 155 53 143 Z"
            fill="url(#rb-violet)"
          />
          <path
            d="M50 110 C50 98 62 93 85 93 C108 93 120 98 120 110 L117 143 C116 155 104 162 85 162 C66 162 54 155 53 143 Z"
            fill="url(#rb-shade-v)"
            opacity="0.45"
          />
          <path
            d="M60 103 Q85 94 110 103"
            stroke="#fff"
            strokeOpacity="0.45"
            strokeWidth="3"
            fill="none"
            strokeLinecap="round"
          />
          <g className="rb-front">
            <rect
              x="63"
              y="112"
              width="44"
              height="34"
              rx="13"
              fill="#0A1428"
              stroke="#9AA6D8"
              strokeOpacity="0.5"
              strokeWidth="1.2"
            />
            <circle cx="85" cy="129" r="10" fill="#14294D" stroke="#2CBDB2" strokeWidth="1.6" />
            <circle
              className="rb-pulse"
              cx="85"
              cy="129"
              r="5"
              fill="url(#rb-bulbg)"
              filter="url(#rb-glow)"
            />
            <circle cx="71" cy="119" r="2" fill="#2CBDB2" />
            <circle cx="99" cy="119" r="2" fill="#5FD4C8" />
          </g>
          <rect x="52" y="148" width="66" height="6" rx="3" fill="#EBEEF8" opacity="0.85" />
          {[64, 72, 80, 88, 96, 104].map((x) => (
            <rect key={x} x={x} y="149.6" width="4" height="2.8" rx="1" fill="#2F5C86" />
          ))}

          {/* cou et capuche (col) */}
          <rect x="76" y="88" width="18" height="10" rx="4" fill="url(#rb-violet-v)" />
          <g className="rb-tog rb-hood">
            <path
              d="M44 98 Q85 116 126 98 L132 112 Q85 134 38 112 Z"
              fill="url(#rb-hoodg)"
              stroke="#2F67B3"
              strokeOpacity="0.6"
              strokeWidth="1.5"
            />
            <path
              d="M76 114 L74 134 M94 114 L96 134"
              stroke="#5FD4C8"
              strokeWidth="2"
              strokeLinecap="round"
            />
          </g>

          {/* tête */}
          <g className="rb-head">
            <g className="rb-tog rb-hood">
              <path
                d="M26 72 C20 24 56 6 85 6 C114 6 150 24 144 72 C144 98 128 104 116 104 L54 104 C42 104 26 98 26 72 Z"
                fill="url(#rb-hoodg)"
                stroke="#2F67B3"
                strokeOpacity="0.7"
                strokeWidth="2"
              />
            </g>
            {/* antenne */}
            <g className="rb-ant">
              <rect x="83.5" y="9" width="3" height="16" rx="1.5" fill="url(#rb-metal)" />
              <circle
                className="rb-pulse"
                cx="85"
                cy="8"
                r="5.5"
                fill="url(#rb-bulbg)"
                filter="url(#rb-glow)"
              />
            </g>
            {/* oreillettes */}
            <rect x="24" y="48" width="12" height="26" rx="6" fill="url(#rb-violet)" />
            <rect x="134" y="48" width="12" height="26" rx="6" fill="url(#rb-violet)" />
            <circle cx="30" cy="56" r="2.2" fill="#2CBDB2" />
            <circle cx="140" cy="56" r="2.2" fill="#2CBDB2" />
            {/* crâne */}
            <path
              d="M34 62 C34 36 52 22 85 22 C118 22 136 36 136 62 C136 82 120 95 85 95 C50 95 34 82 34 62 Z"
              fill="url(#rb-metal-v)"
            />
            <path
              d="M34 62 C34 36 52 22 85 22 C118 22 136 36 136 62 C136 82 120 95 85 95 C50 95 34 82 34 62 Z"
              fill="none"
              stroke="url(#rb-rim)"
              strokeWidth="2.4"
            />
            <path
              d="M48 34 Q85 18 122 34"
              stroke="#fff"
              strokeWidth="3"
              strokeOpacity="0.85"
              fill="none"
              strokeLinecap="round"
            />
            <g className="rb-front">
              {/* visière */}
              <path
                d="M45 57 C45 42 60 36 85 36 C110 36 125 42 125 57 C125 75 110 83 85 83 C60 83 45 75 45 57 Z"
                fill="url(#rb-visor)"
              />
              <path
                d="M45 57 C45 42 60 36 85 36 C110 36 125 42 125 57 C125 75 110 83 85 83 C60 83 45 75 45 57 Z"
                fill="none"
                stroke="#2CBDB2"
                strokeOpacity="0.35"
                strokeWidth="1.2"
              />
              <path
                d="M54 44 Q70 38 90 40"
                stroke="#fff"
                strokeOpacity="0.22"
                strokeWidth="3.4"
                fill="none"
                strokeLinecap="round"
              />

              {/* visage : expressions */}
              <g className="rb-face">
                <g className="rb-faceset f-neutral">
                  <ellipse
                    className="rb-blink"
                    cx="68"
                    cy="57"
                    rx="7"
                    ry="9.5"
                    fill="url(#rb-eye)"
                    filter="url(#rb-glow)"
                  />
                  <ellipse
                    className="rb-blink"
                    cx="102"
                    cy="57"
                    rx="7"
                    ry="9.5"
                    fill="url(#rb-eye)"
                    filter="url(#rb-glow)"
                  />
                  <circle cx="65.5" cy="52.5" r="2.4" fill="#fff" />
                  <circle cx="99.5" cy="52.5" r="2.4" fill="#fff" />
                  <path
                    d="M76 70 Q85 77 94 70"
                    fill="none"
                    stroke="#2CBDB2"
                    strokeWidth="3.2"
                    strokeLinecap="round"
                  />
                </g>
                <g className="rb-faceset f-happy">
                  <path
                    d="M60 59 Q68 47 76 59"
                    fill="none"
                    stroke="#2CBDB2"
                    strokeWidth="4"
                    strokeLinecap="round"
                    filter="url(#rb-glow)"
                  />
                  <path
                    d="M94 59 Q102 47 110 59"
                    fill="none"
                    stroke="#2CBDB2"
                    strokeWidth="4"
                    strokeLinecap="round"
                    filter="url(#rb-glow)"
                  />
                  <path d="M71 66 Q85 82 99 66 Z" fill="#2CBDB2" filter="url(#rb-glow)" />
                  <path d="M76 70 Q85 76 94 70 Z" fill="#EFFFFD" opacity="0.85" />
                </g>
                <g className="rb-faceset f-wink">
                  <ellipse cx="68" cy="57" rx="7" ry="9.5" fill="url(#rb-eye)" filter="url(#rb-glow)" />
                  <circle cx="65.5" cy="52.5" r="2.4" fill="#fff" />
                  <path
                    d="M94 59 Q102 49 110 59"
                    fill="none"
                    stroke="#2CBDB2"
                    strokeWidth="4"
                    strokeLinecap="round"
                    filter="url(#rb-glow)"
                  />
                  <path
                    d="M74 69 Q86 78 98 66"
                    fill="none"
                    stroke="#2CBDB2"
                    strokeWidth="3.4"
                    strokeLinecap="round"
                  />
                </g>
                <g className="rb-faceset f-smirk">
                  <path d="M60 56 Q68 49 76 56 Q68 63 60 56 Z" fill="url(#rb-eye)" filter="url(#rb-glow)" />
                  <path
                    d="M94 56 Q102 49 110 56 Q102 63 94 56 Z"
                    fill="url(#rb-eye)"
                    filter="url(#rb-glow)"
                  />
                  <path
                    d="M62 49 Q68 45 76 49"
                    stroke="#2CBDB2"
                    strokeWidth="2.4"
                    fill="none"
                    strokeLinecap="round"
                  />
                  <path
                    d="M96 46 Q103 44 110 49"
                    stroke="#2CBDB2"
                    strokeWidth="2.4"
                    fill="none"
                    strokeLinecap="round"
                  />
                  <path
                    d="M75 71 Q88 76 99 65"
                    fill="none"
                    stroke="#2CBDB2"
                    strokeWidth="3.4"
                    strokeLinecap="round"
                  />
                </g>
                <g className="rb-faceset f-laugh">
                  <path
                    d="M60 59 Q68 46 76 59"
                    fill="none"
                    stroke="#2CBDB2"
                    strokeWidth="4"
                    strokeLinecap="round"
                    filter="url(#rb-glow)"
                  />
                  <path
                    d="M94 59 Q102 46 110 59"
                    fill="none"
                    stroke="#2CBDB2"
                    strokeWidth="4"
                    strokeLinecap="round"
                    filter="url(#rb-glow)"
                  />
                  <path d="M66 65 Q85 90 104 65 Z" fill="#2CBDB2" filter="url(#rb-glow)" />
                  <path d="M74 74 Q85 86 96 74 Z" fill="#5FD4C8" />
                  <path className="rb-tear" d="M58 62 q-3 6 0 8 q3 -2 0 -8 Z" fill="#B5F5EE" />
                  <path
                    className="rb-tear"
                    style={{ animationDelay: '.3s' }}
                    d="M112 62 q-3 6 0 8 q3 -2 0 -8 Z"
                    fill="#B5F5EE"
                  />
                </g>
                <g className="rb-faceset f-surprise">
                  <ellipse cx="68" cy="56" rx="8.5" ry="11" fill="url(#rb-eye)" filter="url(#rb-glow)" />
                  <ellipse cx="102" cy="56" rx="8.5" ry="11" fill="url(#rb-eye)" filter="url(#rb-glow)" />
                  <circle cx="65.5" cy="51" r="2.8" fill="#fff" />
                  <circle cx="99.5" cy="51" r="2.8" fill="#fff" />
                  <ellipse cx="85" cy="72" rx="4.4" ry="5.2" fill="none" stroke="#2CBDB2" strokeWidth="3" />
                </g>
                <g className="rb-faceset f-think">
                  <ellipse cx="68" cy="55" rx="7" ry="9" fill="url(#rb-eye)" filter="url(#rb-glow)" />
                  <ellipse cx="102" cy="55" rx="7" ry="9" fill="url(#rb-eye)" filter="url(#rb-glow)" />
                  <circle cx="70" cy="50.5" r="2.4" fill="#fff" />
                  <circle cx="104" cy="50.5" r="2.4" fill="#fff" />
                  <path
                    d="M77 71 H92 L96 68"
                    fill="none"
                    stroke="#2CBDB2"
                    strokeWidth="3.2"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </g>
              </g>
              <circle cx="54" cy="70" r="4" fill="#5FD4C8" opacity="0.45" />
              <circle cx="116" cy="70" r="4" fill="#5FD4C8" opacity="0.45" />
            </g>
            {/* lunettes noires (tenue hacker) */}
            <g className="rb-shades">
              <rect
                x="53"
                y="48"
                width="29"
                height="20"
                rx="8"
                fill="#05081C"
                stroke="#2CBDB2"
                strokeWidth="1.6"
              />
              <rect
                x="88"
                y="48"
                width="29"
                height="20"
                rx="8"
                fill="#05081C"
                stroke="#2CBDB2"
                strokeWidth="1.6"
              />
              <path
                d="M82 54 H88 M53 52 L46 50 M117 52 L124 50"
                stroke="#2CBDB2"
                strokeWidth="1.8"
                strokeLinecap="round"
              />
              <path
                d="M58 52 L66 52 M93 52 L101 52"
                stroke="#fff"
                strokeOpacity="0.5"
                strokeWidth="2.4"
                strokeLinecap="round"
              />
            </g>
            {/* capuche : visière avant */}
            <g className="rb-tog rb-hood">
              <path
                d="M31 52 C36 14 134 14 139 52 C122 33 48 33 31 52 Z"
                fill="url(#rb-hoodg)"
                stroke="#2F67B3"
                strokeOpacity="0.7"
                strokeWidth="1.8"
              />
            </g>
          </g>

          {/* bras droit (salue) */}
          <Arm cx={124} side="R" />
          <circle cx="46" cy="112" r="9" fill="url(#rb-violet-v)" />
          <circle cx="124" cy="112" r="9" fill="url(#rb-violet-v)" />
          <circle cx="46" cy="112" r="3.4" fill="#EBEEF8" opacity="0.85" />
          <circle cx="124" cy="112" r="3.4" fill="#EBEEF8" opacity="0.85" />

          {/* idée */}
          <g className="rb-tog rb-bulb">
            <circle cx="138" cy="26" r="8.5" fill="url(#rb-bulbg)" filter="url(#rb-glow)" />
            <rect x="134" y="34" width="8" height="5" rx="2" fill="#EBEEF8" />
            <path
              d="M138 12 V8 M150 17 L153 14 M126 17 L123 14"
              stroke="#EBEEF8"
              strokeWidth="2"
              strokeLinecap="round"
            />
          </g>

          {/* chiffres (tenue hacker) */}
          <g className="rb-tog rb-code" fill="#2CBDB2">
            <text className="rb-digit" x="10" y="74">
              01
            </text>
            <text className="rb-digit" style={{ animationDelay: '.7s' }} x="146" y="62">
              10
            </text>
            <text className="rb-digit" style={{ animationDelay: '1.3s' }} x="4" y="112">
              1
            </text>
            <text className="rb-digit" style={{ animationDelay: '.3s' }} x="150" y="104">
              01
            </text>
          </g>
          {/* tasse de café (assis) */}
          <g className="rb-tog rb-mug">
            <rect x="177" y="118" width="15" height="17" rx="3.5" fill="#EBEEF8" />
            <rect x="177" y="123" width="15" height="4" fill="#2CBDB2" />
            <path
              d="M192 121 Q200 121 200 128 Q200 134 192 133"
              fill="none"
              stroke="#EBEEF8"
              strokeWidth="2.4"
              strokeLinecap="round"
            />
            <path
              className="rb-steam"
              d="M181 114 q-3 -5 0 -9"
              stroke="#EBEEF8"
              strokeOpacity="0.7"
              strokeWidth="1.6"
              fill="none"
              strokeLinecap="round"
            />
            <path
              className="rb-steam"
              style={{ animationDelay: '.6s' }}
              d="M187 114 q-3 -5 0 -9"
              stroke="#EBEEF8"
              strokeOpacity="0.7"
              strokeWidth="1.6"
              fill="none"
              strokeLinecap="round"
            />
          </g>
        </g>
      </g>

      {/* bureau et ordinateur portable (tenue hacker) */}
      <g className="rb-tog rb-desk">
        <rect x="56" y="160" width="58" height="6" rx="3" fill="url(#rb-metal-v)" />
        <rect
          x="59"
          y="128"
          width="52"
          height="32"
          rx="5"
          fill="#14264A"
          stroke="#9AA6D8"
          strokeWidth="1.6"
        />
        <path
          d="M77 137 L69 144 L77 151 M93 137 L101 144 L93 151 M88 135 L82 153"
          fill="none"
          stroke="#2CBDB2"
          strokeWidth="2.4"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <rect x="30" y="166" width="110" height="9" rx="4.5" fill="url(#rb-violet-v)" />
        <rect
          x="36"
          y="175"
          width="98"
          height="32"
          rx="6"
          fill="#14264A"
          stroke="#2CBDB2"
          strokeOpacity="0.45"
          strokeWidth="1.2"
        />
        <rect x="76" y="184" width="18" height="4" rx="2" fill="#9AA6D8" />
      </g>

      {/* chaise : assise (devant) */}
      <g className="rb-tog rb-chairf">
        <rect x="36" y="171" width="98" height="11" rx="5.5" fill="url(#rb-violet-v)" />
        <path d="M44 174 H126" stroke="#fff" strokeOpacity="0.45" strokeWidth="1.6" strokeLinecap="round" />
        <rect x="42" y="181" width="7" height="25" rx="3.5" fill="#1B4F86" />
        <rect x="121" y="181" width="7" height="25" rx="3.5" fill="#1B4F86" />
      </g>
    </svg>
  );
}

/* ------------------------------------------------------------------ fond de la zone */
type ShapeKind = 'star' | 'diamond' | 'tri' | 'dot' | 'plus';
const SHAPES: { x: string; y: string; size: number; color: string; kind: ShapeKind; delay: number }[] = [
  { x: '12%', y: '30%', size: 16, color: '#2CBDB2', kind: 'star', delay: 0 },
  { x: '24%', y: '70%', size: 10, color: '#5FD4C8', kind: 'diamond', delay: 0.6 },
  { x: '34%', y: '18%', size: 9, color: '#EBEEF8', kind: 'dot', delay: 1.1 },
  { x: '10%', y: '58%', size: 13, color: '#EBEEF8', kind: 'plus', delay: 1.6 },
  { x: '66%', y: '78%', size: 14, color: '#5FD4C8', kind: 'star', delay: 0.3 },
  { x: '58%', y: '12%', size: 10, color: '#2CBDB2', kind: 'tri', delay: 0.9 },
  { x: '76%', y: '20%', size: 15, color: '#EBEEF8', kind: 'star', delay: 1.9 },
  { x: '88%', y: '40%', size: 9, color: '#2CBDB2', kind: 'diamond', delay: 0.2 },
  { x: '40%', y: '84%', size: 9, color: '#5FD4C8', kind: 'dot', delay: 1.3 },
  { x: '88%', y: '68%', size: 12, color: '#2CBDB2', kind: 'plus', delay: 0.7 },
];

function Shape({ kind, color, size }: { kind: ShapeKind; color: string; size: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill={color} role="presentation">
      {kind === 'star' && <path d={STAR} />}
      {kind === 'diamond' && <path d="M12 2 L22 12 L12 22 L2 12 Z" />}
      {kind === 'tri' && <path d="M12 3 L22 21 L2 21 Z" />}
      {kind === 'dot' && <circle cx="12" cy="12" r="8" />}
      {kind === 'plus' && <path d="M10 2 H14 V10 H22 V14 H14 V22 H10 V14 H2 V10 H10 Z" />}
    </svg>
  );
}

/** Fond organique translucide centré sur la mascotte (ni cercle ni rectangle) avec étoiles et formes. */
function Backdrop() {
  const blob =
    'M30 124 C10 74 56 34 112 46 C152 54 180 16 230 34 C290 54 324 92 308 146 C296 196 246 216 188 210 C138 206 106 228 62 202 C28 184 40 152 30 124 Z';
  return (
    <div className="rb-drift pointer-events-none absolute inset-x-0 bottom-0 h-[236px]" aria-hidden>
      <svg className="absolute inset-0 size-full" viewBox="0 0 330 236" role="presentation">
        <defs>
          <linearGradient id="rbb-a" x1="0" y1="0" x2="1" y2="0.8">
            <stop offset="0" stopColor="#1F6FB0" stopOpacity="0.32" />
            <stop offset="0.55" stopColor="#2F67B3" stopOpacity="0.22" />
            <stop offset="1" stopColor="#2CBDB2" stopOpacity="0.26" />
          </linearGradient>
          <linearGradient id="rbb-b" x1="1" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#2CBDB2" stopOpacity="0.18" />
            <stop offset="1" stopColor="#1F6FB0" stopOpacity="0.1" />
          </linearGradient>
        </defs>
        <path d={blob} fill="url(#rbb-b)" transform="translate(8 -8) rotate(3 165 118)" />
        <path d={blob} fill="url(#rbb-a)" stroke="#2CBDB2" strokeOpacity="0.3" strokeWidth="1.5" />
      </svg>
      {SHAPES.map((sh, i) => (
        <span
          key={i}
          className="rb-twinkle absolute"
          style={{ left: sh.x, top: sh.y, animationDelay: `${sh.delay}s` }}
        >
          <Shape kind={sh.kind} color={sh.color} size={Math.round(sh.size * 1.5)} />
        </span>
      ))}
    </div>
  );
}

/** Façade de la « maison » de la mascotte (page Assistant IA) : toit, cheminée, fenêtres et porte. */
function HouseArt() {
  return (
    <svg
      className="absolute inset-0 size-full"
      viewBox="0 0 300 440"
      preserveAspectRatio="none"
      aria-hidden
      role="presentation"
    >
      <defs>
        <linearGradient id="rbh-roof" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#4F9BD6" />
          <stop offset="0.5" stopColor="#1F5F9A" />
          <stop offset="1" stopColor="#123058" />
        </linearGradient>
        <linearGradient id="rbh-floor" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#17345C" />
          <stop offset="1" stopColor="#0A1428" />
        </linearGradient>
        <radialGradient id="rbh-light" cx="0.5" cy="1" r="0.8">
          <stop offset="0" stopColor="#2CBDB2" stopOpacity="0.28" />
          <stop offset="1" stopColor="#2CBDB2" stopOpacity="0" />
        </radialGradient>
      </defs>
      {/* lueur du sol */}
      <rect x="0" y="230" width="300" height="210" fill="url(#rbh-light)" />
      {/* toit */}
      <rect
        x="212"
        y="30"
        width="24"
        height="44"
        rx="3"
        fill="#123058"
        stroke="#2CBDB2"
        strokeOpacity="0.4"
      />
      <path
        d="M150 14 L292 112 L8 112 Z"
        fill="url(#rbh-roof)"
        stroke="#2CBDB2"
        strokeOpacity="0.45"
        strokeWidth="1.5"
        strokeLinejoin="round"
      />
      {[44, 62, 80, 98].map((y, i) => (
        <path
          key={y}
          d={`M${150 - (y - 14) * 1.45 + 10} ${y} H${150 + (y - 14) * 1.45 - 10}`}
          stroke="#fff"
          strokeOpacity={0.16 - i * 0.02}
          strokeWidth="2"
          strokeLinecap="round"
        />
      ))}
      <rect x="4" y="110" width="292" height="9" rx="4" fill="#102A4E" stroke="#2CBDB2" strokeOpacity="0.3" />
      <circle cx="150" cy="76" r="15" fill="#0A1428" stroke="#EBEEF8" strokeOpacity="0.7" strokeWidth="2.5" />
      <circle cx="150" cy="76" r="10" fill="#2CBDB2" fillOpacity="0.55" />
      <path d="M150 66 V86 M140 76 H160" stroke="#EBEEF8" strokeOpacity="0.8" strokeWidth="1.6" />
      {/* fenêtres */}
      {[24, 220].map((x) => (
        <g key={x}>
          <rect
            x={x}
            y="152"
            width="56"
            height="64"
            rx="10"
            fill="#2CBDB2"
            fillOpacity="0.12"
            stroke="#1F6FB0"
            strokeWidth="2.5"
          />
          <path
            d={`M${x + 28} 152 V216 M${x} 184 H${x + 56}`}
            stroke="#1F6FB0"
            strokeOpacity="0.8"
            strokeWidth="2"
          />
          <path
            d={`M${x + 8} 162 L${x + 22} 160`}
            stroke="#fff"
            strokeOpacity="0.5"
            strokeWidth="2.4"
            strokeLinecap="round"
          />
        </g>
      ))}
      {/* porte (entrée de la mascotte) : intérieur lumineux, vantail qui s'ouvre */}
      <path d="M92 400 V296 Q92 244 150 244 Q208 244 208 296 V400 Z" fill="#0A1530" />
      <path d="M92 400 V296 Q92 244 150 244 Q208 244 208 296 V400 Z" fill="url(#rbh-light)" />
      <path
        d="M92 400 V296 Q92 244 150 244 Q208 244 208 296 V400 Z"
        fill="none"
        stroke="#2CBDB2"
        strokeOpacity="0.55"
        strokeWidth="2"
      />
      <g className="rbh-leaf">
        <path
          d="M92 400 V296 Q92 244 150 244 Q208 244 208 296 V400 Z"
          fill="url(#rbh-roof)"
          stroke="#2CBDB2"
          strokeOpacity="0.5"
          strokeWidth="1.6"
        />
        <path
          d="M104 400 V298 Q104 256 150 256 Q196 256 196 298 V400"
          fill="none"
          stroke="#fff"
          strokeOpacity="0.25"
          strokeWidth="1.4"
        />
        <circle cx="192" cy="332" r="4" fill="#EBEEF8" />
      </g>
      {/* sol */}
      <rect x="0" y="400" width="300" height="40" fill="url(#rbh-floor)" />
      <path d="M0 400 H300" stroke="#2CBDB2" strokeOpacity="0.4" strokeWidth="1.5" />
      <ellipse cx="150" cy="420" rx="70" ry="9" fill="#1F6FB0" fillOpacity="0.22" />
    </svg>
  );
}

/** Étoiles et formes scintillantes (fond de la maison). */
function Stars() {
  return (
    <>
      {SHAPES.map((sh, i) => (
        <span
          key={i}
          className="rb-twinkle pointer-events-none absolute"
          style={{ left: sh.x, top: sh.y, animationDelay: `${sh.delay}s` }}
        >
          <Shape kind={sh.kind} color={sh.color} size={Math.round(sh.size * 1.3)} />
        </span>
      ))}
    </>
  );
}

/* ------------------------------------------------------------------ composant */
export function RobotGreeter({ variant = 'dashboard' }: { variant?: 'dashboard' | 'assistant' }) {
  const loop = variant === 'assistant' ? ASSIST : DASH;
  const [step, setStep] = useState<Step>({ pose: variant === 'assistant' ? 'inside' : 'enter', ms: 1200 });
  const [closed, setClosed] = useState(false);
  const [joke, setJoke] = useState(JOKES[0] ?? '');
  const root = useRef<HTMLElement>(null);
  const idx = useRef(-1);
  const loopNo = useRef(0);
  const reduced = useRef(
    typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches,
  );

  // Les yeux suivent le curseur (amplitude limitée).
  useEffect(() => {
    if (reduced.current) return;
    let raf = 0;
    const onMove = (e: MouseEvent) => {
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(() => {
        const el = root.current;
        if (!el) return;
        const r = el.getBoundingClientRect();
        const dx = e.clientX - (r.left + r.width / 2);
        const dy = e.clientY - (r.top + r.height / 3);
        const c = (v: number) => Math.max(-1, Math.min(1, v));
        el.style.setProperty('--rb-ex', `${(c(dx / 320) * 4).toFixed(1)}px`);
        el.style.setProperty('--rb-ey', `${(c(dy / 320) * 3).toFixed(1)}px`);
      });
    };
    window.addEventListener('mousemove', onMove);
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener('mousemove', onMove);
    };
  }, []);

  useEffect(() => {
    if (reduced.current) return;
    let timer: ReturnType<typeof setTimeout>;
    const run = () => {
      // 1re étape : arrivée ; ensuite la boucle. La scène « hacker » n'a lieu qu'une boucle sur deux.
      if (idx.current === -1) {
        idx.current = 0;
        const first: Step = { pose: variant === 'assistant' ? 'inside' : 'enter', ms: 1200 };
        setStep(first);
        timer = setTimeout(run, first.ms);
        return;
      }
      let s = loop[idx.current] as Step;
      while (s.hack && loopNo.current % 2 === 0) {
        idx.current += 1;
        s = loop[idx.current] as Step;
      }
      if (s.say === JOKE) setJoke(JOKES[Math.floor(loopNo.current / 2) % JOKES.length] ?? '');
      setStep(s);
      if (idx.current + 1 < loop.length) idx.current += 1;
      else {
        idx.current = variant === 'assistant' ? ASSIST_INTRO.length : 0;
        loopNo.current += 1;
      }
      timer = setTimeout(run, s.ms);
    };
    run();
    return () => clearTimeout(timer);
  }, [loop, variant]);

  const say = step.say === JOKE ? joke : step.say;
  const mono = step.pose === 'hacker';

  if (closed) return null;

  if (variant === 'assistant')
    return (
      <div
        ref={root as never}
        className="rb-root relative h-[440px] w-[300px] overflow-hidden rounded-3xl border border-primary/40 bg-[linear-gradient(180deg,#140d44_0%,#0b1230_55%,#0a1a3a_100%)] shadow-[0_0_30px_-10px_rgb(31_111_176/0.6)] select-none"
        data-pose={step.pose}
        data-face={FACE_OF[step.pose]}
        data-hack="0"
      >
        <style>{CSS}</style>
        <HouseArt />
        <Stars />
        {/* fenêtre : la mascotte nous regarde de l'intérieur */}
        <div
          className="absolute top-[152px] left-[220px] h-16 w-14 overflow-hidden rounded-[10px]"
          aria-hidden
        >
          <svg className="rb-peek" width="56" height="64" viewBox="0 0 56 64" role="presentation">
            <path d="M6 64 C6 38 14 24 28 24 C42 24 50 38 50 64 Z" fill="#DDE3F8" />
            <rect x="11" y="32" width="34" height="22" rx="11" fill="#0D1B33" />
            <g className="rb-face">
              <ellipse cx="21" cy="42" rx="3.6" ry="5.2" fill="#2CBDB2" />
              <ellipse cx="35" cy="42" rx="3.6" ry="5.2" fill="#2CBDB2" />
              <path
                d="M24 49 Q28 52 32 49"
                fill="none"
                stroke="#2CBDB2"
                strokeWidth="1.8"
                strokeLinecap="round"
              />
            </g>
            <line x1="28" y1="24" x2="28" y2="17" stroke="#9AA6D8" strokeWidth="2" strokeLinecap="round" />
            <circle cx="28" cy="15" r="3" fill="#2CBDB2" />
            <g className="rb-peekhand">
              <rect x="44" y="30" width="5" height="22" rx="2.5" fill="#C9D2F0" />
              <circle cx="46.5" cy="29" r="5" fill="#EBEEF8" />
            </g>
          </svg>
        </div>
        <button
          type="button"
          onClick={() => setClosed(true)}
          aria-label="Masquer l’assistant animé"
          title="Masquer (il revient à l’actualisation de la page)"
          className="absolute top-2 right-2 z-10 flex size-7 items-center justify-center rounded-full border border-accent/50 bg-[#0D1B33]/80 text-[#EBEEF8] shadow-[0_0_12px_rgb(44_189_178/0.35)] transition hover:border-accent hover:text-accent focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
        >
          <X className="size-4" aria-hidden />
        </button>
        {say && (
          <div className="pointer-events-none absolute inset-x-3 top-[128px] z-10 flex justify-center">
            <div
              key={`${step.pose}-${say}`}
              className="rb-bubble relative max-w-[270px] rounded-2xl border-2 border-accent/70 bg-[#0D1B33] px-3.5 py-2 text-center text-sm leading-snug font-semibold text-[#EBEEF8] shadow-[0_0_18px_rgb(44_189_178/0.45)]"
            >
              {say}
              <span className="absolute -bottom-[7px] left-10 size-3 rotate-45 border-r-2 border-b-2 border-accent/70 bg-[#0D1B33]" />
            </div>
          </div>
        )}
        <div className="absolute bottom-[34px] left-1/2 -translate-x-1/2" aria-hidden>
          <div className="rb-hr">
            <div className="rb-stand">
              <Robot />
            </div>
          </div>
        </div>
      </div>
    );

  return (
    <div className={`pointer-events-none fixed right-3 z-30 hidden h-[310px] w-[330px] sm:block bottom-0`}>
      <style>{CSS}</style>
      <Backdrop />
      <button
        type="button"
        onClick={() => setClosed(true)}
        aria-label="Masquer l’assistant animé"
        title="Masquer (il revient à l’actualisation de la page)"
        className="pointer-events-auto absolute top-[84px] right-2 z-10 flex size-7 items-center justify-center rounded-full border border-accent/50 bg-[#0D1B33]/80 text-[#EBEEF8] shadow-[0_0_12px_rgb(44_189_178/0.35)] transition hover:border-accent hover:text-accent focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
      >
        <X className="size-4" aria-hidden />
      </button>
      {say && (
        <div className="pointer-events-none absolute right-[calc(50%+58px)] bottom-[196px]">
          <div
            key={`${step.pose}-${say}`}
            className={`rb-bubble relative w-max max-w-[300px] rounded-2xl border-2 border-accent/70 bg-[#0D1B33] px-3.5 py-2 text-center text-sm leading-snug font-semibold text-[#EBEEF8] shadow-[0_0_18px_rgb(44_189_178/0.45)] ${mono ? 'font-mono text-xs' : ''}`}
          >
            {step.arrow && (
              <ArrowLeft className="mr-1.5 inline size-4 align-text-bottom text-accent" aria-hidden />
            )}
            {mono && <span className="text-accent">$ </span>}
            {say}
            <span className="absolute -right-[7px] bottom-3 size-3 rotate-45 border-t-2 border-r-2 border-accent/70 bg-[#0D1B33]" />
          </div>
        </div>
      )}
      <Link
        ref={root as never}
        to="/assistant"
        aria-label="Ouvrir l’assistant IA"
        title="Besoin d’aide ? Ouvrir l’assistant IA"
        className="rb-root pointer-events-auto absolute bottom-8 left-1/2 block -translate-x-1/2 select-none"
        data-pose={step.pose}
        data-face={FACE_OF[step.pose]}
        data-hack={step.hack ? '1' : '0'}
      >
        <div className="rb-stand">
          <Robot />
        </div>
      </Link>
    </div>
  );
}
