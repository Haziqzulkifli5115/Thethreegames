// Sound effects made with the Web Audio API: no audio files to download.
type Sfx = 'click' | 'hover' | 'coin' | 'success' | 'fail' | 'tick' | 'whoosh' | 'type' | 'drumroll' | 'buzzer' | 'ding' | 'sizzle'

let ctx: AudioContext | null = null
let master: GainNode | null = null

function audio() {
  if (!import.meta.client) return null
  if (!ctx) {
    const AC = window.AudioContext || (window as any).webkitAudioContext
    if (!AC) return null
    ctx = new AC()
    master = ctx.createGain()
    master.gain.value = 0.18
    master.connect(ctx.destination)
  }
  if (ctx.state === 'suspended') ctx.resume()
  return ctx
}

function tone(freq: number, dur: number, type: OscillatorType = 'square', delay = 0, vol = 1, slideTo?: number) {
  const a = audio(); if (!a || !master) return
  const t = a.currentTime + delay
  const osc = a.createOscillator()
  const g = a.createGain()
  osc.type = type
  osc.frequency.setValueAtTime(freq, t)
  if (slideTo) osc.frequency.exponentialRampToValueAtTime(slideTo, t + dur)
  g.gain.setValueAtTime(0.0001, t)
  g.gain.exponentialRampToValueAtTime(vol, t + 0.01)
  g.gain.exponentialRampToValueAtTime(0.0001, t + dur)
  osc.connect(g).connect(master)
  osc.start(t)
  osc.stop(t + dur + 0.02)
}

function noise(dur: number, vol = 0.5, delay = 0, highpass = 1000) {
  const a = audio(); if (!a || !master) return
  const buffer = a.createBuffer(1, Math.floor(a.sampleRate * dur), a.sampleRate)
  const data = buffer.getChannelData(0)
  for (let i = 0; i < data.length; i++) data[i] = (Math.random() * 2 - 1) * (1 - i / data.length)
  const src = a.createBufferSource()
  src.buffer = buffer
  const filter = a.createBiquadFilter()
  filter.type = 'highpass'
  filter.frequency.value = highpass
  const g = a.createGain()
  g.gain.value = vol
  src.connect(filter).connect(g).connect(master)
  src.start(a.currentTime + delay)
}

const SOUNDS: Record<Sfx, () => void> = {
  click: () => tone(660, 0.06, 'square', 0, 0.5),
  hover: () => tone(1200, 0.03, 'sine', 0, 0.15),
  coin: () => { tone(988, 0.08, 'square'); tone(1319, 0.25, 'square', 0.08) },
  success: () => [523, 659, 784, 1047].forEach((f, i) => tone(f, 0.18, 'square', i * 0.09, 0.6)),
  fail: () => { tone(330, 0.2, 'sawtooth', 0, 0.5); tone(247, 0.35, 'sawtooth', 0.18, 0.5) },
  tick: () => tone(1800, 0.025, 'square', 0, 0.25),
  whoosh: () => noise(0.35, 0.35, 0, 600),
  type: () => tone(220 + Math.random() * 80, 0.02, 'triangle', 0, 0.12),
  drumroll: () => { for (let i = 0; i < 14; i++) noise(0.05, 0.25, i * 0.05, 200) },
  buzzer: () => tone(140, 0.45, 'sawtooth', 0, 0.6),
  ding: () => { tone(1568, 0.5, 'sine', 0, 0.7); tone(2093, 0.5, 'sine', 0.02, 0.3) },
  sizzle: () => noise(0.9, 0.18, 0, 3000),
}

export function useSfx() {
  const muted = useState<boolean>('sfx-muted', () => import.meta.client && localStorage.getItem('arcade-muted') === '1')
  function play(name: Sfx) {
    if (muted.value) return
    try { SOUNDS[name]() } catch { /* audio not allowed yet */ }
  }
  function toggle() {
    muted.value = !muted.value
    localStorage.setItem('arcade-muted', muted.value ? '1' : '0')
    if (!muted.value) play('coin')
  }
  return { play, muted, toggle }
}
