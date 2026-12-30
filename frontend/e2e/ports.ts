// Set E2E_PORT to run several shards side by side, each with its own server and data.
export const PORT = Number(process.env.E2E_PORT ?? 8123);
export const STUB = PORT + 1;
