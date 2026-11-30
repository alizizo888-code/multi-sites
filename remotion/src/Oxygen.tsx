import React from 'react';
import {
  AbsoluteFill, Sequence, useCurrentFrame, useVideoConfig, interpolate, spring, Easing,
  OffthreadVideo, Audio, staticFile, random,
} from 'remotion';
import {loadFont} from '@remotion/google-fonts/Cairo';

export const {fontFamily} = loadFont('normal', {weights: ['400', '700', '900'], subsets: ['arabic', 'latin']});

export type Caption = {text: string; startMs: number; endMs: number; speaker?: string};
export type Clip = {src: string; seconds: number};
export type OxygenProps = {
  mode: 'standalone' | 'clips';
  service: string; city: string; hook: string; errorCode: string; errorMeaning: string;
  fixLine: string; resultLine: string; phones: string[]; site: string; services: string[];
  clips: Clip[]; captions: Caption[]; music: string; voice: string;
};

const NAVY = '#0a1a9c';
const TEAL = '#14c4d4';
const INTRO = 60, HEAT = 210, ERR = 240, FIX = 180, END = 210;

export const oxygenDuration = (p: OxygenProps, fps: number) => {
  if (p.mode === 'clips' && p.clips?.length) {
    return 45 + p.clips.reduce((s, c) => s + Math.round((c.seconds || 8) * fps), 0) + END;
  }
  return INTRO + HEAT + ERR + FIX + END;
};

const src = (s: string) => (/^https?:/.test(s) ? s : staticFile(s));
const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;

// ---------------- اللوجو البيضاوي (نسخة فيكتور من لوجو أكسجين) ----------------
export const Badge: React.FC<{size?: number; delay?: number}> = ({size = 760, delay = 0}) => {
  const f = useCurrentFrame() - delay;
  const {fps} = useVideoConfig();
  const s = spring({frame: f, fps, config: {damping: 12, mass: 0.8}});
  const shine = interpolate(f, [12, 42], [-0.6, 1.6], clamp);
  const h = size * 0.36;
  return (
    <div style={{width: size, height: h, scale: String(s), position: 'relative'}}>
      <svg width={size} height={h} viewBox="0 0 760 274">
        <defs>
          <linearGradient id="bg" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#1530c8" /><stop offset="1" stopColor={NAVY} />
          </linearGradient>
          <clipPath id="ov"><ellipse cx="380" cy="137" rx="372" ry="129" /></clipPath>
          <linearGradient id="sh" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0" stopColor="#fff" stopOpacity="0" /><stop offset=".5" stopColor="#fff" stopOpacity=".55" />
            <stop offset="1" stopColor="#fff" stopOpacity="0" />
          </linearGradient>
        </defs>
        <ellipse cx="380" cy="137" rx="376" ry="133" fill="#fff" />
        <ellipse cx="380" cy="137" rx="364" ry="122" fill="url(#bg)" />
        <ellipse cx="380" cy="137" rx="348" ry="108" fill="none" stroke="#fff" strokeWidth="5" />
        <text x="380" y="172" textAnchor="middle" fill="#fff" fontFamily={fontFamily} fontWeight={900} fontSize="112" letterSpacing="4">OXYGEN</text>
        <g clipPath="url(#ov)">
          <rect x={shine * 760 - 120} y="0" width="160" height="274" fill="url(#sh)" transform="skewX(-20)" />
        </g>
      </svg>
    </div>
  );
};

// ندف تلج / جزيئات هوا
export const Snow: React.FC<{n?: number; color?: string; speed?: number}> = ({n = 40, color = '#bfefff', speed = 1}) => {
  const f = useCurrentFrame();
  const {width, height} = useVideoConfig();
  return (
    <AbsoluteFill>
      {new Array(n).fill(0).map((_, i) => {
        const x = random('x' + i) * width;
        const y = ((random('y' + i) * height + f * (2 + random('s' + i) * 4) * speed) % (height + 40)) - 20;
        const r = 3 + random('r' + i) * 7;
        return <div key={i} style={{position: 'absolute', left: x + Math.sin((f + i * 9) / 14) * 18, top: y, width: r, height: r,
          borderRadius: r, background: color, opacity: 0.35 + random('o' + i) * 0.5, filter: 'blur(0.5px)'}} />;
      })}
    </AbsoluteFill>
  );
};

const Title: React.FC<{text: string; delay?: number; size?: number; color?: string; y?: number}> = ({text, delay = 0, size = 96, color = '#fff', y = 0}) => {
  const f = useCurrentFrame() - delay;
  const {fps} = useVideoConfig();
  const words = text.split(' ');
  return (
    <div style={{direction: 'rtl', display: 'flex', flexWrap: 'wrap', justifyContent: 'center', gap: '0 22px', padding: '0 70px',
      translate: `0px ${y}px`, fontFamily, fontWeight: 900, fontSize: size, color, lineHeight: 1.25, textAlign: 'center',
      textShadow: '0 6px 24px rgba(0,0,0,.45)'}}>
      {words.map((w, i) => {
        const s = spring({frame: f - i * 4, fps, config: {damping: 14}});
        return <span key={i} style={{display: 'inline-block', opacity: s, translate: `0px ${(1 - s) * 60}px`, scale: String(0.7 + 0.3 * s)}}>{w}</span>;
      })}
    </div>
  );
};

// ---------------- المكيف الداخلي (SVG) ----------------
const ACUnit: React.FC<{state: 'error' | 'ok' | 'switch'; code: string; switchAt?: number}> = ({state, code, switchAt = 0}) => {
  const f = useCurrentFrame();
  const ok = state === 'ok' || (state === 'switch' && f >= switchAt);
  const blink = !ok && f % 24 < 14;
  const flap = ok ? interpolate(f - switchAt, [0, 20], [0, 28], clamp) : 0;
  const shake = !ok ? Math.sin(f * 1.7) * 2 : 0;
  return (
    <div style={{position: 'relative', width: 900, height: 900, translate: `${shake}px 0px`}}>
      <svg width="900" height="420" viewBox="0 0 900 420">
        <defs>
          <linearGradient id="ac" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#ffffff" /><stop offset="1" stopColor="#dfe6ee" /></linearGradient>
          <filter id="gl"><feGaussianBlur stdDeviation="10" /></filter>
        </defs>
        <rect x="40" y="60" width="820" height="250" rx="40" fill="url(#ac)" stroke="#c7d1dc" strokeWidth="4" />
        <rect x="40" y="60" width="820" height="70" rx="40" fill="#f6f9fc" />
        {[0, 1, 2, 3, 4, 5, 6].map((i) => <rect key={i} x={90 + i * 105} y="88" width="80" height="10" rx="5" fill="#d5dde6" />)}
        <rect x="90" y="260" width="720" height="14" rx="7" fill="#c3ccd6" />
        <rect x="110" y={292 + flap * 0.9} width="680" height={22 + flap * 0.5} rx="11" fill="#b4bfcb" opacity={1 - flap / 120} />
        {/* الشاشة */}
        {!ok && <rect x="640" y="168" width="170" height="78" rx="14" fill="#ff2a2a" opacity={blink ? 0.55 : 0.1} filter="url(#gl)" />}
        <rect x="650" y="176" width="150" height="62" rx="12" fill="#0b1220" />
        <text x="725" y="225" textAnchor="middle" fontFamily={fontFamily} fontWeight={900} fontSize="44"
          fill={ok ? '#3bff9a' : blink ? '#ff3b3b' : '#5a1010'}>{ok ? '22°' : code}</text>
        <text x="150" y="220" fontFamily={fontFamily} fontWeight={900} fontSize="40" fill={NAVY} opacity=".8">OXYGEN</text>
      </svg>
      {/* نقط مية لما يكون عطلان */}
      {!ok && [0, 1, 2].map((i) => {
        const t = (f + i * 22) % 66;
        return <div key={i} style={{position: 'absolute', left: 300 + i * 150, top: 320 + t * 7, width: 16, height: 24,
          borderRadius: '50% 50% 50% 50% / 60% 60% 40% 40%', background: '#7cc6ff', opacity: interpolate(t, [0, 50, 66], [1, 1, 0])}} />;
      })}
      {/* هوا بارد */}
      {ok && <svg width="900" height="520" viewBox="0 0 900 520" style={{position: 'absolute', top: 330, left: 0}}>
        {[0, 1, 2, 3, 4].map((i) => (
          <path key={i} d={`M ${170 + i * 140} 0 C ${120 + i * 140} 160, ${260 + i * 140} 300, ${180 + i * 140} 500`}
            stroke={i % 2 ? TEAL : '#9fe8ff'} strokeWidth="10" fill="none" strokeLinecap="round"
            strokeDasharray="60 50" strokeDashoffset={-(f - switchAt) * 6 - i * 20}
            opacity={interpolate(f - switchAt, [0, 25], [0, 0.85], clamp)} />
        ))}
      </svg>}
    </div>
  );
};

// ---------------- المشاهد ----------------
const Intro: React.FC<{p: OxygenProps}> = ({p}) => {
  const f = useCurrentFrame();
  return (
    <AbsoluteFill style={{background: `radial-gradient(circle at 50% 40%, #1d3fd6 0%, ${NAVY} 45%, #040a3a 100%)`, alignItems: 'center', justifyContent: 'center'}}>
      <Snow n={50} />
      <Badge />
      <div style={{marginTop: 60, fontFamily, fontWeight: 700, fontSize: 52, color: '#cfe9ff', direction: 'rtl',
        opacity: interpolate(f, [18, 32], [0, 1], clamp)}}>{p.services.join(' • ')}</div>
    </AbsoluteFill>
  );
};

const Heat: React.FC<{p: OxygenProps}> = ({p}) => {
  const f = useCurrentFrame();
  const temp = Math.round(interpolate(f, [10, 120], [32, 48], {...clamp, easing: Easing.out(Easing.cubic)}));
  const merc = interpolate(temp, [30, 50], [80, 560]);
  return (
    <AbsoluteFill style={{background: 'linear-gradient(180deg,#ff9a3c 0%,#ff5e1a 45%,#7a1d05 100%)', alignItems: 'center'}}>
      <div style={{position: 'absolute', top: 120, width: 420, height: 420, borderRadius: 420,
        background: 'radial-gradient(circle,#fff7c2 0%,#ffd24a 40%,rgba(255,170,0,0) 70%)', scale: String(1 + Math.sin(f / 8) * 0.04)}} />
      {[0, 1, 2, 3, 4, 5].map((i) => (
        <div key={i} style={{position: 'absolute', left: 0, right: 0, top: 650 + i * 110, height: 6, opacity: 0.25,
          background: '#fff', translate: `${Math.sin((f + i * 20) / 10) * 40}px 0px`, filter: 'blur(3px)'}} />
      ))}
      <svg width="200" height="700" viewBox="0 0 200 700" style={{position: 'absolute', right: 90, top: 520}}>
        <rect x="70" y="20" width="60" height="560" rx="30" fill="#fff" opacity=".9" />
        <rect x="85" y={580 - merc} width="30" height={merc} rx="15" fill="#e3121b" />
        <circle cx="100" cy="620" r="62" fill="#e3121b" stroke="#fff" strokeWidth="10" />
      </svg>
      <div style={{position: 'absolute', top: 560, left: 90, fontFamily, fontWeight: 900, fontSize: 210, color: '#fff',
        textShadow: '0 10px 40px rgba(0,0,0,.4)'}}>{temp}°</div>
      <div style={{position: 'absolute', top: 1180, width: '100%'}}><Title text={p.hook} delay={20} size={104} /></div>
    </AbsoluteFill>
  );
};

const ErrorScene: React.FC<{p: OxygenProps}> = ({p}) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const pop = spring({frame: f - 40, fps, config: {damping: 10}});
  return (
    <AbsoluteFill style={{background: 'linear-gradient(180deg,#2a0f14 0%,#140a1e 100%)', alignItems: 'center'}}>
      <div style={{position: 'absolute', top: 300}}><ACUnit state="error" code={p.errorCode} /></div>
      <div style={{position: 'absolute', top: 1060, scale: String(pop), background: '#ff2a2a', color: '#fff', borderRadius: 40,
        padding: '22px 54px', fontFamily, fontWeight: 900, fontSize: 70, direction: 'rtl', boxShadow: '0 20px 60px rgba(255,42,42,.45)'}}>
        ⚠️ كود {p.errorCode} = {p.errorMeaning}
      </div>
      <div style={{position: 'absolute', top: 120, width: '100%'}}><Title text="العطل ظهر على الشاشة!" delay={6} size={84} color="#ffd1d1" /></div>
    </AbsoluteFill>
  );
};

const FixScene: React.FC<{p: OxygenProps}> = ({p}) => {
  const f = useCurrentFrame();
  return (
    <AbsoluteFill style={{background: `linear-gradient(180deg,#e9fbff 0%,#9fe3ff 55%,${TEAL} 100%)`, alignItems: 'center'}}>
      <Snow n={45} color="#ffffff" speed={0.8} />
      <div style={{position: 'absolute', top: 300}}><ACUnit state="switch" code={p.errorCode} switchAt={45} /></div>
      <div style={{position: 'absolute', top: 120, width: '100%'}}><Title text={p.fixLine} size={80} color={NAVY} /></div>
      {f > 60 && <div style={{position: 'absolute', top: 1250, width: '100%'}}><Title text={p.resultLine} delay={60} size={110} color={NAVY} /></div>}
    </AbsoluteFill>
  );
};

const WhatsApp: React.FC = () => (
  <svg width="64" height="64" viewBox="0 0 64 64"><circle cx="32" cy="32" r="30" fill="#25D366" />
    <path d="M22 44l2-7a14 14 0 1 1 5 5z" fill="none" stroke="#fff" strokeWidth="4" strokeLinejoin="round" /></svg>
);

export const EndCard: React.FC<{p: OxygenProps}> = ({p}) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  return (
    <AbsoluteFill style={{background: `radial-gradient(circle at 50% 30%, #1d3fd6 0%, ${NAVY} 50%, #040a3a 100%)`, alignItems: 'center', fontFamily, direction: 'rtl'}}>
      <Snow n={40} />
      <div style={{position: 'absolute', top: 170}}><Badge size={680} /></div>
      <div style={{position: 'absolute', top: 470, display: 'flex', gap: 18, flexWrap: 'wrap', justifyContent: 'center', padding: '0 60px'}}>
        {p.services.map((s, i) => {
          const k = spring({frame: f - 14 - i * 5, fps, config: {damping: 12}});
          return <div key={s} style={{scale: String(k), background: TEAL, color: '#04123d', fontWeight: 900, fontSize: 52,
            borderRadius: 60, padding: '14px 40px'}}>{s}</div>;
        })}
      </div>
      <div style={{position: 'absolute', top: 760, display: 'flex', flexDirection: 'column', gap: 34, alignItems: 'center'}}>
        {p.phones.map((ph, i) => {
          const k = spring({frame: f - 40 - i * 8, fps, config: {damping: 14}});
          return <div key={ph} style={{opacity: k, translate: `0px ${(1 - k) * 50}px`, display: 'flex', alignItems: 'center', gap: 26,
            background: 'rgba(255,255,255,.1)', border: '3px solid rgba(255,255,255,.35)', borderRadius: 30, padding: '18px 48px'}}>
            <WhatsApp /><span style={{direction: 'ltr', color: '#fff', fontWeight: 900, fontSize: 92, letterSpacing: 4}}>{ph}</span></div>;
        })}
      </div>
      <div style={{position: 'absolute', top: 1230, color: '#bfe8ff', fontWeight: 700, fontSize: 64, opacity: interpolate(f, [60, 80], [0, 1], clamp)}}>{p.site}</div>
      <div style={{position: 'absolute', top: 1340, color: '#fff', fontWeight: 900, fontSize: 70, opacity: interpolate(f, [70, 90], [0, 1], clamp)}}>📍 {p.city}</div>
      <div style={{position: 'absolute', top: 1500, color: '#fff', fontWeight: 900, fontSize: 84, scale: String(1 + Math.sin(f / 6) * 0.03),
        opacity: interpolate(f, [85, 100], [0, 1], clamp)}}>اطلب فنيّك الحين 👇</div>
    </AbsoluteFill>
  );
};

// ---------------- الترجمة المتزامنة ----------------
const Captions: React.FC<{caps: Caption[]; offsetMs?: number}> = ({caps, offsetMs = 0}) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const ms = (f / fps) * 1000 - offsetMs;
  const c = caps.find((x) => ms >= x.startMs && ms <= x.endMs);
  if (!c) return null;
  const words = c.text.split(' ');
  const shown = Math.ceil(interpolate(ms, [c.startMs, c.startMs + Math.min(1400, (c.endMs - c.startMs) * 0.6)], [1, words.length], clamp));
  const k = interpolate(ms, [c.startMs, c.startMs + 180], [0, 1], clamp);
  return (
    <AbsoluteFill style={{justifyContent: 'flex-end', alignItems: 'center', paddingBottom: 230}}>
      <div style={{opacity: k, scale: String(0.9 + 0.1 * k), direction: 'rtl', maxWidth: 960, textAlign: 'center', fontFamily}}>
        {c.speaker && <div style={{display: 'inline-block', background: TEAL, color: '#04123d', fontWeight: 900, fontSize: 38,
          borderRadius: 20, padding: '4px 22px', marginBottom: 12}}>{c.speaker}</div>}
        <div style={{background: 'rgba(4,10,58,.78)', borderRadius: 28, padding: '20px 36px', color: '#fff', fontWeight: 900, fontSize: 62, lineHeight: 1.35}}>
          {words.map((w, i) => <span key={i} style={{opacity: i < shown ? 1 : 0.18, color: i === shown - 1 ? '#7ff0ff' : '#fff'}}>{w} </span>)}
        </div>
      </div>
    </AbsoluteFill>
  );
};

const CornerBadge: React.FC = () => (
  <div style={{position: 'absolute', top: 60, left: 50, scale: '0.32', transformOrigin: 'top left'}}><Badge delay={-60} /></div>
);

// ---------------- الفيلم ----------------
export const Oxygen: React.FC<OxygenProps> = (p) => {
  const {fps} = useVideoConfig();
  const music = p.music ? <Audio src={src(p.music)} volume={0.18} /> : null;
  const voice = p.voice ? <Audio src={src(p.voice)} /> : null;
  if (p.mode === 'clips' && p.clips?.length) {
    let t = 45;
    return (
      <AbsoluteFill style={{background: '#000'}}>
        <Sequence durationInFrames={45}><Intro p={p} /></Sequence>
        {p.clips.map((c, i) => {
          const d = Math.round((c.seconds || 8) * fps); const from = t; t += d;
          return (
            <Sequence key={i} from={from} durationInFrames={d}>
              <ClipFade d={d}><OffthreadVideo src={src(c.src)} style={{width: '100%', height: '100%', objectFit: 'cover'}} /></ClipFade>
            </Sequence>
          );
        })}
        <Sequence from={45} durationInFrames={t - 45}><CornerBadge /><Captions caps={p.captions} offsetMs={1500} /></Sequence>
        <Sequence from={t} durationInFrames={END}><EndCard p={p} /></Sequence>
        {music}{voice}
      </AbsoluteFill>
    );
  }
  return (
    <AbsoluteFill style={{background: '#000'}}>
      <Sequence durationInFrames={INTRO}><Intro p={p} /></Sequence>
      <Sequence from={INTRO} durationInFrames={HEAT}><Heat p={p} /></Sequence>
      <Sequence from={INTRO + HEAT} durationInFrames={ERR}><ErrorScene p={p} /></Sequence>
      <Sequence from={INTRO + HEAT + ERR} durationInFrames={FIX}><FixScene p={p} /></Sequence>
      <Sequence from={INTRO + HEAT + ERR + FIX} durationInFrames={END}><EndCard p={p} /></Sequence>
      <Sequence durationInFrames={INTRO + HEAT + ERR + FIX}><Captions caps={p.captions} /></Sequence>
      {music}{voice}
    </AbsoluteFill>
  );
};

const ClipFade: React.FC<{d: number; children: React.ReactNode}> = ({d, children}) => {
  const f = useCurrentFrame();
  const o = interpolate(f, [0, 8, d - 8, d], [0, 1, 1, 0], clamp);
  return <AbsoluteFill style={{opacity: o}}>{children}</AbsoluteFill>;
};
