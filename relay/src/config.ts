export function config(env = process.env) {
  const port = Number(env.PORT ?? 8080);
  if (!Number.isInteger(port) || port < 1 || port > 65535) throw Error("Invalid PORT");
  if ((env.SMS_PROVIDER ?? "fake") !== "fake" || (env.PUSH_SENDER ?? "fake") !== "fake")
    throw Error("Unsupported provider");
  return { port, database: env.DATABASE_URL, opsToken: env.OPS_TOKEN };
}
