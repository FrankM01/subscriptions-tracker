import { afterEach, expect, it, vi } from "vitest";
import { ApiError, request } from "./index";
import * as auth from "../auth";

afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); });

it("waits for a refreshed token and preserves method, body and explicit headers", async () => {
  let refresh!: (token: string) => void;
  vi.spyOn(auth, "getAccessToken").mockReturnValue(new Promise((resolve) => { refresh = resolve; }));
  const fetch = vi.fn().mockResolvedValue(new Response('{"saved":true}', { status: 200 }));
  vi.stubGlobal("fetch", fetch);
  const pending = request<{ saved: boolean }>("/test", {
    method: "PATCH", body: '{"amount":"8.10","notes":null}', headers: { "X-Test": "preserved" },
  });
  expect(fetch).not.toHaveBeenCalled();
  refresh("fresh-token");
  await expect(pending).resolves.toEqual({ saved: true });
  expect(fetch).toHaveBeenCalledWith("/test", {
    method: "PATCH", body: '{"amount":"8.10","notes":null}',
    headers: { Authorization: "Bearer fresh-token", "Content-Type": "application/json", "X-Test": "preserved" },
  });
});

it("supports unauthenticated local mode without adding JSON headers to a GET", async () => {
  vi.spyOn(auth, "getAccessToken").mockResolvedValue(undefined);
  const fetch = vi.fn().mockResolvedValue(new Response("[]"));
  vi.stubGlobal("fetch", fetch);
  await request("/test");
  expect(fetch).toHaveBeenCalledWith("/test", { headers: {} });
});

it("turns an expired session into the existing 401 message without sending a request", async () => {
  vi.spyOn(auth, "getAccessToken").mockRejectedValue(new Error("private-auth-detail"));
  const fetch = vi.fn(); vi.stubGlobal("fetch", fetch);
  await expect(request("/test")).rejects.toMatchObject({
    name: "ApiError", status: 401, message: "La sesión expiró. Inicia sesión nuevamente.",
  });
  expect(fetch).not.toHaveBeenCalled();
});

it("keeps network failures distinct from HTTP errors", async () => {
  vi.spyOn(auth, "getAccessToken").mockResolvedValue(undefined);
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("offline")));
  await expect(request("/test")).rejects.toMatchObject({
    name: "ApiError", status: 0,
    message: "No se pudo conectar con la aplicación. Verifica que el servidor esté activo.",
  });
});

it.each([
  [409, '{"detail":"Conflicto de pago."}', "Conflicto de pago."],
  [422, '{"detail":[{"msg":"Campo obligatorio."},{"msg":"Importe inválido."}]}', "Campo obligatorio. Importe inválido."],
  [503, "upstream unavailable", "La solicitud falló (503)."],
  [500, '{}', "La solicitud falló (500)."],
])("preserves error envelopes and non-JSON fallback (%s)", async (status, body, message) => {
  vi.spyOn(auth, "getAccessToken").mockResolvedValue(undefined);
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(body, { status })));
  await expect(request("/test")).rejects.toMatchObject({ name: "ApiError", status, message });
});

it("does not parse JSON for a successful 204 response", async () => {
  vi.spyOn(auth, "getAccessToken").mockResolvedValue(undefined);
  const response = new Response(null, { status: 204 });
  const json = vi.spyOn(response, "json");
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response));
  await expect(request<void>("/test", { method: "DELETE" })).resolves.toBeUndefined();
  expect(json).not.toHaveBeenCalled();
});

it("exposes one ApiError constructor through the transport public entry", async () => {
  const { ApiError: direct } = await import("./request");
  expect(new ApiError(409, "Conflict")).toBeInstanceOf(direct);
});
