import { alertAt, physioAt, SCENARIO_LENGTH_S, statusAt } from '@/demo/scenario';

import type { BleLink, BleNotify, BleNotifyKind, BleState, BleTarget, BleUnit, PairingGatt } from './types';

/**
 * In-memory BleLink for Jest, the web build and screenshots (same idea as FakeFaceSource). Tests
 * drive it with setState() / emit(); `handlers` answer reads and writes like a Pi would.
 */
export class FakeBleLink implements BleLink {
  state: BleState = 'idle';
  lastNotifyAt: number | null = null;
  deviceId: string | null = null;
  rssi: number | null = -55;
  lastError: string | null = null;
  /** Units scan() returns. */
  nearby: BleUnit[] = [{ id: 'fake-device', name: 'RTDMS-Pi', rssi: -55 }];
  target: BleTarget | null = null;
  /** Canned answers: read('health'), command(), incident(). Missing handler rejects. */
  handlers: {
    settings?: () => unknown;
    health?: () => unknown;
    command?: (body: unknown) => unknown;
    incident?: (body: unknown) => unknown;
    open?: (deviceId: string) => PairingGatt | Promise<PairingGatt>;
  } = {};
  /** Phone Bluetooth switch, as radioOn() reports it. */
  radio = true;
  written: { char: 'settings' | 'command' | 'incident'; body: unknown }[] = [];
  private stateCbs = new Set<(s: BleState) => void>();
  private notifyCbs = new Set<(n: BleNotify) => void>();
  private autoplayTimer: ReturnType<typeof setInterval> | null = null;
  private autoplayStarted = Date.now();

  start(target: BleTarget) {
    this.target = target;
    this.setState('scanning');
  }
  stop() {
    this.clearAutoplay();
    this.target = null;
    this.setState('idle');
  }
  btOff = false;
  onState(cb: (s: BleState) => void) {
    this.stateCbs.add(cb);
    return () => void this.stateCbs.delete(cb);
  }
  onNotify(cb: (n: BleNotify) => void) {
    this.notifyCbs.add(cb);
    return () => void this.notifyCbs.delete(cb);
  }
  setState(s: BleState) {
    if (s === this.state) return;
    this.state = s;
    if (s === 'online') this.deviceId = this.target?.deviceId ?? 'fake-device';
    if (s === 'offline' || s === 'idle') this.clearAutoplay();
    this.stateCbs.forEach((cb) => cb(s));
  }
  emit(kind: BleNotifyKind, value: unknown, at = Date.now()) {
    this.lastNotifyAt = at;
    this.notifyCbs.forEach((cb) => cb({ kind, value, at }));
  }
  private need<T>(h: (() => T) | undefined): Promise<T> {
    if (this.state !== 'online' || !h) return Promise.reject(new Error('ble: not online or no handler'));
    return Promise.resolve(h());
  }
  read(char: 'settings' | 'health') {
    return this.need(this.handlers[char]);
  }
  async writeSettings(body: unknown) {
    if (this.state !== 'online') throw new Error('ble: not online');
    this.written.push({ char: 'settings', body });
  }
  command(body: unknown) {
    this.written.push({ char: 'command', body });
    const h = this.handlers.command;
    return this.need(h && (() => h(body)));
  }
  incident(body: unknown) {
    this.written.push({ char: 'incident', body });
    const h = this.handlers.incident;
    return this.need(h && (() => h(body)));
  }
  async scan(name: string) {
    return this.nearby.filter((u) => u.name === name);
  }
  async radioOn() {
    return this.radio;
  }
  async open(deviceId: string): Promise<PairingGatt> {
    if (!this.handlers.open) throw new Error('ble: unit unreachable');
    return this.handlers.open(deviceId);
  }
  async readRssi() {
    return this.state === 'online' ? this.rssi : null;
  }

  autoplay(demoNow?: () => number): () => void {
    const getNow = demoNow ?? (() => ((Date.now() - this.autoplayStarted) / 1000) % SCENARIO_LENGTH_S);
    const tick = () => {
      if (this.state === 'online') {
        const t = getNow();
        this.emit('alert', alertAt(t));
        this.emit('status', statusAt(t));
        this.emit('physio', physioAt(t));
      }
    };
    this.clearAutoplay();
    this.autoplayTimer = setInterval(tick, 1000);
    tick();
    return () => this.clearAutoplay();
  }

  private clearAutoplay(): void {
    if (this.autoplayTimer) {
      clearInterval(this.autoplayTimer);
      this.autoplayTimer = null;
    }
  }
}
