/**
 * How long each frame really took. A scene that only draws when something changes can sit idle between two
 * frames, and that pause isn't a slow frame. Two frames count as neighbours when no browser frame passed
 * between them without the scene drawing.
 */
export class FramePace {
  private last: number | null = null;
  private next: number | null = null;
  private waiting = false;

  constructor(
    private readonly frameTime: () => number = () => Number(document.timeline.currentTime ?? performance.now()),
    private readonly schedule: (callback: (at: number) => void) => void = (callback) => void requestAnimationFrame(callback),
  ) {}

  /** Call once per drawn frame. Milliseconds since the previous one, or null after a pause. */
  frame(): number | null {
    const at = this.frameTime();
    const elapsed = this.last !== null && (this.waiting || this.next === at) ? at - this.last : null;
    this.last = at;
    if (!this.waiting) this.watchNextFrame();
    return elapsed !== null && elapsed > 0 ? elapsed : null;
  }

  private watchNextFrame(): void {
    this.waiting = true;
    this.next = null;
    this.schedule((t) => {
      this.waiting = false;
      this.next = t;
      if (t === this.last) this.watchNextFrame(); // the scene drew first in this one: watch the one after
    });
  }
}
