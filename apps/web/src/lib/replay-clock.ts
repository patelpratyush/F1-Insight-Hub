export const REPLAY_SPEEDS = [0.1, 0.25, 0.5, 1, 1.5, 2, 4] as const;
export type ReplaySpeed = (typeof REPLAY_SPEEDS)[number];
export interface Loop {
  start: number;
  end: number;
  label: string;
}

/** Playback controls as React sees them. The position is left out: read `clock.t` or subscribe to frames. */
export interface ClockStatus {
  playing: boolean;
  speed: ReplaySpeed;
  loop: Loop | null;
}

/**
 * The one clock every view of a replay reads: 2D map, 3D scene, charts and HUD. Milliseconds since the
 * laps started, clamped to [0, duration]. It lives outside React so that a frame costs no render.
 */
export class ReplayClock {
  t = 0;
  status: ClockStatus;
  private readonly onFrame = new Set<(t: number) => void>();
  private readonly onStatus = new Set<() => void>();
  private frame = 0;
  private last: number | null = null;

  constructor(readonly duration: number, speed: ReplaySpeed = 1) {
    this.status = { playing: false, speed, loop: null };
  }

  private set(patch: Partial<ClockStatus>) {
    this.status = { ...this.status, ...patch };
    for (const fn of this.onStatus) fn();
  }

  private move(t: number) {
    this.t = t;
    for (const fn of this.onFrame) fn(t);
  }

  private readonly tick = (now: number) => {
    const { playing, speed, loop } = this.status;
    if (!playing) return;
    if (this.last !== null) {
      let next = this.t + (now - this.last) * speed;
      if (loop && this.t < loop.end && next >= loop.end) next = loop.start;
      if (next >= this.duration) {
        this.move(this.duration);
        this.last = null;
        this.set({ playing: false });
        return;
      }
      this.move(next);
    }
    this.last = now;
    this.frame = requestAnimationFrame(this.tick);
  };

  readonly play = () => {
    if (this.duration <= 0 || this.status.playing) return;
    const { loop } = this.status;
    if (loop && (this.t >= loop.end || this.t < loop.start)) this.move(loop.start);
    else if (this.t >= this.duration) this.move(0);
    this.last = null;
    this.set({ playing: true });
    this.frame = requestAnimationFrame(this.tick);
  };

  readonly pause = () => {
    cancelAnimationFrame(this.frame);
    this.last = null;
    if (this.status.playing) this.set({ playing: false });
  };

  readonly toggle = () => (this.status.playing ? this.pause() : this.play());

  readonly seek = (ms: number) => this.move(Math.min(Math.max(ms, 0), this.duration));

  readonly setSpeed = (speed: ReplaySpeed) => {
    this.last = null; // the time already passed belongs to the old speed
    this.set({ speed });
  };

  /** Repeat one stretch, or null to play straight through. Jumps to its start if the clock is outside it. */
  readonly setLoop = (loop: Loop | null) => {
    this.set({ loop });
    if (loop && (this.t < loop.start || this.t >= loop.end)) this.move(loop.start);
  };

  readonly subscribe = (fn: () => void) => {
    this.onStatus.add(fn);
    return () => void this.onStatus.delete(fn);
  };
  readonly getStatus = () => this.status;

  /** Called with every new position, playing or seeking. Not called on subscribe. */
  readonly subscribeFrame = (fn: (t: number) => void) => {
    this.onFrame.add(fn);
    return () => void this.onFrame.delete(fn);
  };
}
