export function config(env = process.env) {
  const port = Number(env.PORT ?? 8080);
  if (!Number.isInteger(port) || port < 1 || port > 65535) throw Error("Invalid PORT");
  const push = env.PUSH_SENDER ?? "fake";
  if ((env.SMS_PROVIDER ?? "fake") !== "fake" || (push !== "fake" && push !== "fcm"))
    throw Error("Unsupported provider");
  return { port, push, database: env.DATABASE_URL, opsToken: env.OPS_TOKEN };
}
