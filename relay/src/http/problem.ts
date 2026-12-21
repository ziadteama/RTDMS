export class Problem extends Error {
  readonly status: number;
  readonly type: string;
  readonly retry?: number;
  constructor(status: number, type: string, retry?: number) {
    super(type);
    this.status = status;
    this.type = type;
    this.retry = retry;
  }
}
export function fail(status: number, type: string): never {
  throw new Problem(status, type);
}
