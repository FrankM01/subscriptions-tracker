import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import ts from "typescript";
import { checkArchitecture } from "./check-architecture.mjs";

function check(files, options = {}) {
  const temporary = fs.mkdtempSync(path.join(os.tmpdir(), "budget-architecture-"));
  const root = path.join(temporary, "src");
  try {
    for (const [filename, content] of Object.entries(files)) {
      const target = path.join(root, filename);
      fs.mkdirSync(path.dirname(target), { recursive: true });
      fs.writeFileSync(target, content);
    }
    return checkArchitecture({ sourceRoot: root, compilerOptions: {
      module: ts.ModuleKind.ESNext, moduleResolution: ts.ModuleResolutionKind.Bundler,
      baseUrl: root, paths: { "@/*": ["*"] },
    }, ...options });
  } finally {
    fs.rmSync(temporary, { recursive: true, force: true });
  }
}

const targets = {
  "shared/lib/format.ts": "export const value = 1;",
  "features/debts/index.ts": 'export { value } from "./internal"; export type { Value } from "./internal";',
  "features/debts/internal.ts": "export const value = 1; export type Value = number;",
  "features/expenses/index.ts": "export const value = 2;",
  "app/App.tsx": "export const value = 3;",
};

for (const [label, source, dependency] of [
  ["shared to shared", "shared/api/client.ts", '../../shared/lib/format'],
  ["feature to shared", "features/debts/api.ts", '../../shared/lib/format'],
  ["feature to itself", "features/debts/api.ts", './internal'],
  ["feature to public entry", "features/expenses/api.ts", '../debts'],
  ["composition to public entry", "app/routes.ts", '../features/debts'],
]) {
  test(`allows ${label}`, () => {
    const result = check({ ...targets, [source]: `import { value } from "${dependency}";` });
    assert.deepEqual(result.violations, []);
  });
}

for (const [label, source, statement] of [
  ["shared to feature", "shared/api/client.ts", 'import { value } from "../../features/debts";'],
  ["shared to app", "shared/api/client.ts", 'import { value } from "../../app/App";'],
  ["shared to legacy", "shared/api/client.ts", 'import type { UtilityEntry } from "../../types";'],
  ["feature to app", "features/expenses/api.ts", 'import { value } from "../../app/App";'],
  ["cross-feature deep import", "features/expenses/api.ts", 'import { value } from "../debts/internal";'],
  ["cross-feature reexport", "features/expenses/api.ts", 'export * from "../debts/internal";'],
  ["cross-feature type", "features/expenses/api.ts", 'import type { Value } from "../debts/internal";'],
  ["cross-feature type expression", "features/expenses/api.ts", 'type T = import("../debts/internal").Value;'],
  ["aliased deep import", "features/expenses/api.ts", 'import { value } from "@/features/debts/internal";'],
  ["dynamic deep import", "features/expenses/api.ts", 'const load = () => import("../debts/internal");'],
  ["CommonJS deep import", "features/expenses/api.ts", 'const load = require("../debts/internal");'],
  ["nonliteral dynamic path", "features/expenses/api.ts", 'const load = (target: string) => import(target);'],
  ["unresolved local", "shared/api/client.ts", 'import { value } from "./missing";'],
]) {
  test(`rejects ${label}`, () => {
    const result = check({ ...targets, [source]: statement });
    assert.equal(result.violations.length, 1, result.violations.join("\n"));
    assert.match(result.violations[0], new RegExp(`^${source.replaceAll(".", "\\.")}:1:`));
  });
}

test("accepts public dynamic imports and public type reexports", () => {
  assert.deepEqual(check({ ...targets, "features/expenses/api.ts":
    'export type { Value } from "../debts"; const load = () => import("../debts");',
  }).violations, []);
});

test("rejects the former A10 type-only exception", () => {
  const source = "features/utilities/lib/payments.ts";
  const valid = check({ ...targets, [source]: 'import type { UtilityEntry } from "../../../types";' });
  assert.equal(valid.violations.length, 1);
  assert.equal(check({ ...targets, [source]: 'import { UtilityEntry } from "../../../types";' }).violations.length, 1);
  assert.equal(check({ ...targets, "features/utilities/other.ts": 'import type { UtilityEntry } from "../../types";' }).violations.length, 1);
});

for (const [label, source, statement] of [
  ["composition to private implementation", "app/routes.ts", 'import { value } from "../features/debts/internal";'],
  ["composition to aliased private types", "app/routes.ts", 'import type { Value } from "@/features/debts/internal";'],
  ["composition private reexport", "app/routes.ts", 'export * from "../features/debts/internal";'],
  ["composition dynamic private import", "app/routes.ts", 'const load = () => import("../features/debts/internal");'],
  ["unclassified legacy source", "pages/Debts.tsx", 'export const value = 1;'],
  ["unclassified root helper", "format.ts", 'export const value = 1;'],
  ["root entry bypassing composition", "main.tsx", 'import { value } from "./features/debts";'],
]) {
  test(`rejects ${label}`, () => {
    const result = check({ ...targets, [source]: statement });
    assert.equal(result.violations.length, 1, result.violations.join("\n"));
  });
}

test("allows the stable entrypoint and shared test infrastructure", () => {
  assert.deepEqual(check({ ...targets,
    "main.tsx": 'import { start } from "./app/bootstrap"; import "./styles.css";',
    "app/bootstrap.tsx": "export function start() {}",
    "shared/test/setup.ts": 'import { value } from "../lib/format";',
  }).violations, []);
});

for (const [label, one, two] of [
  ["normal imports", 'import { b } from "./two"; export const a = 1;', 'import { a } from "./one"; export const b = 2;'],
  ["type-only imports", 'import type { B } from "./two"; export type A = number;', 'import type { A } from "./one"; export type B = number;'],
  ["dynamic imports", 'export const a = () => import("./two");', 'export const b = () => import("./one");'],
  ["reexports", 'export { b } from "./two";', 'export { a } from "./one";'],
]) {
  test(`reports cycles through ${label}`, () => {
    const result = check({ "shared/one.ts": one, "shared/two.ts": two });
    assert.deepEqual(result.violations, ["dependency cycle: shared/one.ts -> shared/two.ts -> shared/one.ts"]);
  });
}

test("reports cross-feature cycles even through public interfaces", () => {
  const result = check({
    "features/debts/index.ts": 'export { a } from "./internal";',
    "features/debts/internal.ts": 'import { b } from "../expenses"; export const a = 1;',
    "features/expenses/index.ts": 'export { b } from "./internal";',
    "features/expenses/internal.ts": 'import { a } from "../debts"; export const b = 2;',
  });
  assert.equal(result.violations.length, 1);
  assert.match(result.violations[0], /^dependency cycle:/);
  assert.match(result.violations[0], /features\/debts\/index.ts/);
  assert.match(result.violations[0], /features\/expenses\/index.ts/);
});

test("accepts a diamond dependency graph without executing its code", () => {
  assert.deepEqual(check({
    "shared/one.ts": 'import "./two"; import "./three";',
    "shared/two.ts": 'import "./four";',
    "shared/three.ts": 'import "./four";',
    "shared/four.ts": 'throw new Error("must not execute");',
  }).violations, []);
});
