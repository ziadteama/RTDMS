const events = new Set(["volatile_storage", "started", "worker_failed", "retention_failed", "startup_failed", "database_error", "fcm_credentials_invalid"]);
export function createConsoleLogger() {
  // Only fixed event codes cross the logging boundary. Drop all arbitrary fields.
  function log(level: string) {
    return (event: string, ...fields: unknown[]) => {
      const entry = { level, event: events.has(event) ? event : "redacted", ts: Date.now(), redacted: !!fields.length };
      process.stdout.write(JSON.stringify(entry) + "\n");
    };
  }
  return { info: log("INFO"), warn: log("WARN"), error: log("ERROR") };
}
