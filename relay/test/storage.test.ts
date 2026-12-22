import { readdirSync, readFileSync } from "node:fs";
import { expect, test, vi } from "vitest";
import { createConsoleLogger } from "../src/log/Logger.ts";

test("log boundary drops arbitrary text, names, numbers and nested coordinates", () => {
  const write = vi.spyOn(process.stdout, "write").mockReturnValue(true);
  try {
    const log = createConsoleLogger();
    log.warn("Alice +123456789", { driver_name: "Alice", phone: "+123456789" });
    log.error("worker_failed", { location: { lat: 12.345, lon: 67.891 } });
    expect(JSON.stringify(write.mock.calls)).not.toMatch(/Alice|123456789|12\.345|67\.891/);
    expect(write.mock.calls[1]?.[0]).toContain("worker_failed");
  } finally { write.mockRestore(); }
});

test("migration defines every table referenced in PgStore", () => {
  const sql = readdirSync("migrations").filter(file => file.endsWith(".sql"))
    .map(file => readFileSync("migrations/" + file, "utf8")).join("\n");
  const source = readFileSync("src/store/PgStore.ts", "utf8");
  const tables = new Set([...source.matchAll(/\b(?:FROM|INTO|UPDATE|JOIN)\s+([a-z_]+)/g)].map(m => m[1]));
  expect(tables).toEqual(new Set(["installations", "emergencies", "outbox", "invite_attempts"]));
  for (const table of tables) expect(sql).toMatch(new RegExp("CREATE TABLE " + table + " \\([\\s\\S]+?\\);", "i"));
});
