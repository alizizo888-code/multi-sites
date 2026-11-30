import React from 'react';
import {AbsoluteFill, Sequence, Img, Audio, staticFile, useCurrentFrame, useVideoConfig, interpolate, spring} from 'remotion';
import {Badge, Snow, EndCard, fontFamily} from './Oxygen';

export type DScene = {image: string; motion: string; chip?: string; startMs: number; endMs: number};
export type DLine = {audio: string; startMs: number; endMs: number; text: string; speaker: string; face: string; narrator: boolean; onEnd?: boolean};
export type DialogueProps = {
  title: string; service: string; city: string; phones: string[]; site: string; services: string[];
  scenes: DScene[]; lines: DLine[]; endStartMs: number; totalMs: number; music: string;
};

const TEAL = '#14c4d4';
const NAVY = '#0a1a9c';
const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;
const XF = 12; // تداخل المشاهد (فريمات)

const KenBurns: React.FC<{src: string; motion: string; d: number}> = ({src, motion, d}) => {
  const f = useCurrentFrame();
  const p = interpolate(f, [0, d], [0, 1], clamp);
  let scale = 1.1, x = 0, y = 0;
  if (motion === 'in') scale = 1.03 + 0.13 * p;
  else if (motion === 'out') scale = 1.16 - 0.13 * p;
  else if (motion === 'left') x = interpolate(p, [0, 1], [3, -3]);
  else if (motion === 'right') x = interpolate(p, [0, 1], [-3, 3]);
  else if (motion === 'up') y = interpolate(p, [0, 1], [3, -3]);
  const o = interpolate(f, [0, XF], [0, 1], clamp);
  return (
    <AbsoluteFill style={{opacity: o, overflow: 'hidden'}}>
      <Img src={staticFile(src)} style={{width: '100%', height: '100%', objectFit: 'cover', scale: String(scale), translate: `${x}% ${y}%`}} />
    </AbsoluteFill>
  );
};

const Chip: React.FC<{text: string}> = ({text}) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const k = spring({frame: f - 12, fps, config: {damping: 12}});
  return (
    <AbsoluteFill style={{alignItems: 'center', paddingTop: 230}}>
      <div style={{scale: String(k), background: 'rgba(255,255,255,.95)', color: NAVY, fontFamily, fontWeight: 900, fontSize: 58,
        borderRadius: 50, padding: '16px 44px', direction: 'rtl', boxShadow: '0 16px 50px rgba(0,0,0,.35)', border: `5px solid ${TEAL}`}}>{text}</div>
    </AbsoluteFill>
  );
};

const Speech: React.FC<{l: DLine}> = ({l}) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const durF = ((l.endMs - l.startMs) / 1000) * fps;
  const k = spring({frame: f, fps, config: {damping: 14}});
  const words = l.text.split(' ');
  const shown = Math.ceil(interpolate(f, [0, durF * 0.92], [1, words.length], clamp));
  const talk = 1 + Math.abs(Math.sin(f / 2.3)) * 0.06 * (f < durF ? 1 : 0);
  return (
    <AbsoluteFill style={{justifyContent: 'flex-end', alignItems: 'center', paddingBottom: 170, fontFamily, direction: 'rtl'}}>
      <div style={{opacity: k, translate: `0px ${(1 - k) * 40}px`, width: 980, display: 'flex', flexDirection: 'column', alignItems: 'flex-start', gap: 14}}>
        <div style={{display: 'flex', alignItems: 'center', gap: 18}}>
          {l.face ? (
            <div style={{width: 170, height: 170, borderRadius: 170, overflow: 'hidden', border: `7px solid ${TEAL}`, scale: String(talk),
              boxShadow: `0 0 ${20 + Math.abs(Math.sin(f / 3)) * 25}px ${TEAL}`}}>
              <Img src={staticFile(l.face)} style={{width: '100%', height: '100%', objectFit: 'cover'}} />
            </div>
          ) : (
            <div style={{width: 110, height: 110, borderRadius: 110, background: NAVY, border: `6px solid ${TEAL}`, display: 'flex',
              alignItems: 'center', justifyContent: 'center', fontSize: 56, scale: String(talk)}}>🎙️</div>
          )}
          <div style={{background: TEAL, color: '#04123d', fontWeight: 900, fontSize: 44, borderRadius: 24, padding: '6px 26px'}}>{l.speaker}</div>
        </div>
        <div style={{background: 'rgba(4,10,58,.82)', borderRadius: 30, padding: '22px 36px', color: '#fff', fontWeight: 900, fontSize: 60, lineHeight: 1.4,
          border: '3px solid rgba(255,255,255,.15)'}}>
          {words.map((w, i) => <span key={i} style={{opacity: i < shown ? 1 : 0.2, color: i === shown - 1 ? '#7ff0ff' : '#fff'}}>{w} </span>)}
        </div>
      </div>
    </AbsoluteFill>
  );
};

export const Dialogue: React.FC<DialogueProps> = (p) => {
  const {fps} = useVideoConfig();
  const fr = (ms: number) => Math.round((ms / 1000) * fps);
  const intro = fr(p.scenes[0]?.startMs ?? 1600);
  const endF = fr(p.endStartMs);
  const total = fr(p.totalMs);
  return (
    <AbsoluteFill style={{background: '#000'}}>
      {p.scenes.map((s, i) => (
        <Sequence key={'s' + i} from={Math.max(0, fr(s.startMs) - XF)} durationInFrames={fr(s.endMs) - fr(s.startMs) + XF * 2}>
          <KenBurns src={s.image} motion={s.motion} d={fr(s.endMs) - fr(s.startMs) + XF * 2} />
          {s.chip ? <Chip text={s.chip} /> : null}
        </Sequence>
      ))}
      {/* تدرّج للقراءة + لوجو صغير */}
      <Sequence from={intro} durationInFrames={endF - intro}>
        <AbsoluteFill style={{background: 'linear-gradient(180deg, rgba(0,0,0,.35) 0%, rgba(0,0,0,0) 22%, rgba(0,0,0,0) 55%, rgba(0,0,0,.55) 100%)'}} />
        <div style={{position: 'absolute', top: 56, left: 44, scale: '0.3', transformOrigin: 'top left'}}><Badge delay={-60} /></div>
      </Sequence>
      {/* البداية */}
      <Sequence durationInFrames={intro + XF}>
        <IntroCard d={intro + XF} title={p.title} />
      </Sequence>
      {/* الحوار */}
      {p.lines.map((l, i) => (
        <Sequence key={'l' + i} from={fr(l.startMs)} durationInFrames={Math.max(1, fr(l.endMs) - fr(l.startMs) + 8)}>
          <Audio src={staticFile(l.audio)} />
          {!l.onEnd && <Speech l={l} />}
        </Sequence>
      ))}
      {/* الخاتمة */}
      <Sequence from={endF} durationInFrames={total - endF}>
        <EndCard p={{...p, mode: 'standalone', hook: '', errorCode: '', errorMeaning: '', fixLine: '', resultLine: '', clips: [], captions: [], voice: ''} as any} />
      </Sequence>
      {p.music ? <Audio src={staticFile(p.music)} volume={0.12} loop /> : null}
    </AbsoluteFill>
  );
};

const IntroCard: React.FC<{d: number; title: string}> = ({d, title}) => {
  const f = useCurrentFrame();
  const o = interpolate(f, [d - XF, d], [1, 0], clamp);
  return (
    <AbsoluteFill style={{opacity: o, background: `radial-gradient(circle at 50% 40%, #1d3fd6 0%, ${NAVY} 50%, #040a3a 100%)`, alignItems: 'center', justifyContent: 'center'}}>
      <Snow n={40} />
      <Badge />
      <div style={{marginTop: 50, fontFamily, fontWeight: 900, fontSize: 64, color: '#fff', direction: 'rtl', textAlign: 'center', padding: '0 60px',
        opacity: interpolate(f, [10, 22], [0, 1], clamp)}}>{title}</div>
    </AbsoluteFill>
  );
};
