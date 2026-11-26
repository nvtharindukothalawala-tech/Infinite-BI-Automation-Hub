import "server-only";

const profiles = {
  local: {
    backendUrl: "http://127.0.0.1:8000",
    frontendOrigin: "http://127.0.0.1:3000",
    frontendHost: "127.0.0.1:3000",
    localhostHost: "localhost:3000",
  },
  isolated: {
    backendUrl: "http://127.0.0.1:8001",
    frontendOrigin: "http://127.0.0.1:3001",
    frontendHost: "127.0.0.1:3001",
    localhostHost: "localhost:3001",
  },
} as const;

export function getLocalRuntime() {
  const profile =
    process.env.INFINITE_RUNTIME_PROFILE ?? "local";

  if (profile !== "local" && profile !== "isolated") {
    throw new Error("Invalid local runtime profile.");
  }

  const config = profiles[profile];

  if (
    process.env.INFINITE_API_BASE_URL !== config.backendUrl
  ) {
    throw new Error("Backend configuration mismatch.");
  }

  return config;
}
