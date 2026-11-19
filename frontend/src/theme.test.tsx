import { readFileSync } from "node:fs";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ThemeToggle } from "./components/ThemeToggle";
import { getTheme, setTheme, THEME_STORAGE_KEY } from "./theme";

const html = readFileSync("index.html", "utf8");
const bootstrap = html.match(/<script>([\s\S]*?)<\/script>/)![1];
function boot() { new Function(bootstrap)(); }

beforeEach(() => {
  localStorage.clear();
  document.documentElement.dataset.theme = "dark";
  document.head.insertAdjacentHTML("beforeend", '<meta name="theme-color" content="#000000">');
});
afterEach(() => {
  cleanup(); vi.restoreAllMocks(); localStorage.clear();
  document.documentElement.dataset.theme = "dark";
  document.querySelector('meta[name="theme-color"]')?.remove();
});

it("uses dark before startup even without a saved preference or with an invalid value", () => {
  expect(html).toContain('data-theme="dark"');
  expect(html.indexOf(bootstrap)).toBeLessThan(html.indexOf('/src/main.tsx'));
  boot(); expect(getTheme()).toBe("dark");
  localStorage.setItem(THEME_STORAGE_KEY, "system");
  boot(); expect(getTheme()).toBe("dark");
});

it("applies a saved light preference before startup and updates browser chrome", () => {
  localStorage.setItem(THEME_STORAGE_KEY, "light");
  boot();
  expect(getTheme()).toBe("light");
  expect(document.querySelector('meta[name="theme-color"]')).toHaveAttribute("content", "#f5f7f5");
});

it("switches with the keyboard and restores the explicit choice on a later load", async () => {
  const user = userEvent.setup();
  render(<ThemeToggle />);
  await user.tab();
  expect(screen.getByRole("button", { name: "Activar modo claro" })).toHaveFocus();
  await user.keyboard("{Enter}");
  expect(screen.getByRole("button", { name: "Activar modo oscuro" })).toBeInTheDocument();
  expect(localStorage.getItem(THEME_STORAGE_KEY)).toBe("light");
  document.documentElement.dataset.theme = "dark";
  boot(); expect(getTheme()).toBe("light");
  await user.click(screen.getByRole("button", { name: "Activar modo oscuro" }));
  expect(getTheme()).toBe("dark");
  expect(localStorage.getItem(THEME_STORAGE_KEY)).toBe("dark");
  expect(document.querySelector('meta[name="theme-color"]')).toHaveAttribute("content", "#000000");
});

it("keeps switching usable when browser storage is blocked", async () => {
  vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => { throw new Error("Blocked"); });
  vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw new Error("Blocked"); });
  expect(boot).not.toThrow();
  expect(getTheme()).toBe("dark");
  render(<ThemeToggle />);
  await userEvent.click(screen.getByRole("button", { name: "Activar modo claro" }));
  expect(getTheme()).toBe("light");
  expect(screen.getByRole("button", { name: "Activar modo oscuro" })).toBeInTheDocument();
});

it("synchronizes a preference change or reset from another tab", async () => {
  render(<ThemeToggle />);
  localStorage.setItem(THEME_STORAGE_KEY, "light");
  window.dispatchEvent(new StorageEvent("storage", { key: THEME_STORAGE_KEY, newValue: "light", storageArea: localStorage }));
  expect(await screen.findByRole("button", { name: "Activar modo oscuro" })).toBeInTheDocument();
  localStorage.clear();
  window.dispatchEvent(new StorageEvent("storage", { key: null, storageArea: localStorage }));
  expect(await screen.findByRole("button", { name: "Activar modo claro" })).toBeInTheDocument();
});

it("does not reset the theme for unrelated storage changes", () => {
  setTheme("light"); render(<ThemeToggle />);
  window.dispatchEvent(new StorageEvent("storage", { key: "unrelated", newValue: "dark", storageArea: localStorage }));
  expect(getTheme()).toBe("light");
});
