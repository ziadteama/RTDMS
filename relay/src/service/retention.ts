import { DAY, type Store } from "../store/Store.ts";

export function retention(store: Store, clock = Date.now, coordinateLeadMs = 0) {
  const now = clock();
  return store.purge(now - DAY + coordinateLeadMs, now - 30 * DAY);
}
