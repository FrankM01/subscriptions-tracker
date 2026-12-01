import ReactDOM, { type Root } from "react-dom/client";
import { act, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import * as auth from "../shared/auth";
import { startApplication } from "./bootstrap";

vi.mock("./App", () => ({ App: () => <div>Aplicación lista</div> }));

const roots: Root[] = [];
afterEach(async () => {
  await act(async () => { for (const root of roots.splice(0)) root.unmount(); });
  document.getElementById("root")?.remove();
  vi.restoreAllMocks();
});

function prepare() {
  const container = document.createElement("div");
  container.id = "root"; document.body.append(container);
  const createRoot = ReactDOM.createRoot;
  vi.spyOn(ReactDOM, "createRoot").mockImplementation((...args) => {
    const root = createRoot(...args); roots.push(root); return root;
  });
}

it("shows connection status until authentication finishes before mounting routes", async () => {
  prepare();
  let authenticated!: () => void;
  vi.spyOn(auth, "initializeAuthentication").mockReturnValue(new Promise<void>((resolve) => { authenticated = resolve; }));
  await act(async () => { startApplication(); });
  expect(screen.getByRole("status")).toHaveTextContent("Conectando con el inicio de sesión…");
  expect(screen.queryByText("Aplicación lista")).not.toBeInTheDocument();
  await act(async () => { authenticated(); });
  expect(screen.getByText("Aplicación lista")).toBeInTheDocument();
  expect(screen.queryByRole("status")).not.toBeInTheDocument();
});

it("shows the recoverable startup error when authentication fails", async () => {
  prepare();
  vi.spyOn(auth, "initializeAuthentication").mockRejectedValue(new Error("configuration unavailable"));
  await act(async () => { startApplication(); });
  expect(screen.getByRole("alert")).toHaveTextContent("No se pudo iniciar la sesión");
  expect(screen.getByRole("button", { name: "Reintentar" })).toBeInTheDocument();
  expect(screen.queryByText("Aplicación lista")).not.toBeInTheDocument();
});
