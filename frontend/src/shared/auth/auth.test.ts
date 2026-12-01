import { afterEach, beforeEach, expect, it, vi } from "vitest";

const mock = vi.hoisted(() => ({
  construct: vi.fn(),
  client: {
    init: vi.fn(), updateToken: vi.fn(), clearToken: vi.fn(), login: vi.fn(), logout: vi.fn(),
    token: "initial-token" as string | undefined,
    tokenParsed: undefined as Record<string, string> | undefined,
  },
}));
vi.mock("keycloak-js", () => ({ default: vi.fn(function (options: unknown) {
  mock.construct(options);
  return mock.client;
}) }));

const config = { enabled: true, url: "https://identity.example.test", realm: "budget", clientId: "budget-web" };
beforeEach(() => {
  vi.resetModules();
  vi.clearAllMocks();
  mock.client.init.mockReset().mockResolvedValue(true);
  mock.client.updateToken.mockReset().mockResolvedValue(false);
  mock.client.login.mockReset().mockResolvedValue(undefined);
  mock.client.logout.mockReset().mockResolvedValue(undefined);
  mock.client.token = "initial-token"; mock.client.tokenParsed = undefined;
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify(config))));
});
afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); });

it("uses login-required with PKCE and only the public configuration", async () => {
  const auth = await import("./index");
  await auth.initializeAuthentication();
  expect(fetch).toHaveBeenCalledWith("/auth/config");
  expect(mock.construct).toHaveBeenCalledWith({ url: config.url, realm: config.realm, clientId: config.clientId });
  expect(mock.client.init).toHaveBeenCalledWith({ onLoad: "login-required", pkceMethod: "S256" });
});

it("supports disabled authentication without constructing Keycloak", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response('{"enabled":false}')));
  const auth = await import("./index");
  await auth.initializeAuthentication();
  expect(mock.construct).not.toHaveBeenCalled();
  await expect(auth.getAccessToken()).resolves.toBeUndefined();
  expect(auth.getAuthenticatedUserLabel()).toBeUndefined();
  await auth.logout();
  expect(mock.client.logout).not.toHaveBeenCalled();
});

it("rejects an unavailable auth configuration", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("unavailable", { status: 503 })));
  const auth = await import("./index");
  await expect(auth.initializeAuthentication()).rejects.toThrow("No se pudo cargar la configuración de inicio de sesión.");
  expect(mock.construct).not.toHaveBeenCalled();
});

it.each(["url", "realm", "clientId"])("rejects a missing %s before initializing Keycloak", async (field) => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ ...config, [field]: undefined }))));
  const auth = await import("./index");
  await expect(auth.initializeAuthentication()).rejects.toThrow("La configuración de inicio de sesión está incompleta.");
  expect(mock.construct).not.toHaveBeenCalled();
});

it("rejects a session that Keycloak could not authenticate", async () => {
  mock.client.init.mockResolvedValue(false);
  const auth = await import("./index");
  await expect(auth.initializeAuthentication()).rejects.toThrow("No se pudo establecer una sesión autenticada.");
});

it("returns the refreshed token with a 30-second validity window", async () => {
  const auth = await import("./index"); await auth.initializeAuthentication();
  mock.client.updateToken.mockImplementation(async () => { mock.client.token = "renewed-token"; return true; });
  await expect(auth.getAccessToken()).resolves.toBe("renewed-token");
  expect(mock.client.updateToken).toHaveBeenCalledWith(30);
});

it("clears the expired token and requests login at the current URL", async () => {
  const auth = await import("./index"); await auth.initializeAuthentication();
  mock.client.updateToken.mockRejectedValue(new Error("expired"));
  await expect(auth.getAccessToken()).rejects.toThrow("La sesión expiró. Inicia sesión nuevamente.");
  expect(mock.client.clearToken).toHaveBeenCalledOnce();
  expect(mock.client.login).toHaveBeenCalledWith({ redirectUri: window.location.href });
});

it.each([
  [{ preferred_username: "Usuario", email: "user@example.test" }, "Usuario"],
  [{ email: "user@example.test" }, "user@example.test"],
  [{}, "Cuenta"],
  [undefined, undefined],
])("keeps account label precedence (%j)", async (claims, expected) => {
  const auth = await import("./index"); await auth.initializeAuthentication();
  mock.client.tokenParsed = claims;
  expect(auth.getAuthenticatedUserLabel()).toBe(expected);
});

it("logs out with a redirect to the application origin", async () => {
  const auth = await import("./index"); await auth.initializeAuthentication();
  await auth.logout();
  expect(mock.client.logout).toHaveBeenCalledWith({ redirectUri: window.location.origin });
});
