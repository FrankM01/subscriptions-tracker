/** Enforce complete frontend boundaries and a cycle-free local import graph. */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import ts from "typescript";

const slash = (value) => value.split(path.sep).join("/");
const featureOf = (value) => /^features\/([^/]+)\//.exec(value)?.[1];
const classified = (value) => value === "main.tsx" || /^(app|features|shared)\//.test(value);

function moduleReferences(source) {
  const references = [];
  function add(node, specifier, typeOnly = false) {
    references.push({ node, specifier: ts.isStringLiteralLike(specifier) ? specifier.text : null, typeOnly });
  }
  function visit(node) {
    if (ts.isImportDeclaration(node)) {
      const clause = node.importClause;
      const bindings = clause?.namedBindings;
      const typeOnly = Boolean(clause?.isTypeOnly || (!clause?.name && bindings && ts.isNamedImports(bindings)
        && bindings.elements.length > 0 && bindings.elements.every((entry) => entry.isTypeOnly)));
      add(node, node.moduleSpecifier, typeOnly);
    } else if (ts.isExportDeclaration(node) && node.moduleSpecifier) {
      const bindings = node.exportClause;
      const typeOnly = Boolean(node.isTypeOnly || (bindings && ts.isNamedExports(bindings)
        && bindings.elements.length > 0 && bindings.elements.every((entry) => entry.isTypeOnly)));
      add(node, node.moduleSpecifier, typeOnly);
    } else if (ts.isImportEqualsDeclaration(node) && ts.isExternalModuleReference(node.moduleReference)
      && node.moduleReference.expression) {
      add(node, node.moduleReference.expression, node.isTypeOnly);
    } else if (ts.isImportTypeNode(node) && ts.isLiteralTypeNode(node.argument)) {
      add(node, node.argument.literal, true);
    } else if (ts.isCallExpression(node) && (node.expression.kind === ts.SyntaxKind.ImportKeyword
      || (ts.isIdentifier(node.expression) && node.expression.text === "require"))) {
      add(node, node.arguments[0] ?? node);
    }
    ts.forEachChild(node, visit);
  }
  visit(source);
  return references;
}

export function dependencyCycles(graph) {
  const visited = new Set(); const active = new Set(); const trail = []; const cycles = [];
  function visit(node) {
    if (active.has(node)) { cycles.push([...trail.slice(trail.indexOf(node)), node].join(" -> ")); return; }
    if (visited.has(node)) return;
    visited.add(node); active.add(node); trail.push(node);
    for (const target of [...(graph.get(node) ?? [])].sort()) visit(target);
    trail.pop(); active.delete(node);
  }
  for (const node of [...graph.keys()].sort()) visit(node);
  return cycles;
}

export function checkArchitecture({ sourceRoot, compilerOptions }) {
  const root = path.resolve(sourceRoot);
  const violations = [];
  const files = ts.sys.readDirectory(root, [".ts", ".tsx"], ["**/node_modules/**"]);
  const graph = new Map(files.map((filename) => [slash(path.relative(root, filename)), new Set()]));
  for (const filename of files) {
    const relative = slash(path.relative(root, filename));
    if (!classified(relative)) {
      violations.push(`${relative}:1: unclassified source location`);
      continue;
    }
    const source = ts.createSourceFile(filename, fs.readFileSync(filename, "utf8"), ts.ScriptTarget.Latest, true);
    for (const reference of moduleReferences(source)) {
      const { line } = source.getLineAndCharacterOfPosition(reference.node.getStart(source));
      const location = `${relative}:${line + 1}`;
      if (reference.specifier === null) {
        violations.push(`${location}: dynamic module paths cannot be checked`);
        continue;
      }
      const resolved = ts.resolveModuleName(reference.specifier, filename, compilerOptions, ts.sys).resolvedModule;
      if (!resolved) {
        const alias = Object.keys(compilerOptions.paths ?? {}).some((key) => reference.specifier.startsWith(key.split("*")[0]));
        // Runtime assets are checked by Vite; local code must always resolve.
        if ((reference.specifier.startsWith(".") || alias) && !/\.(css|svg|png|jpg|webp)$/.test(reference.specifier)) {
          violations.push(`${location}: unresolved local dependency ${reference.specifier}`);
        }
        continue;
      }
      if (resolved.isExternalLibraryImport) continue;
      const target = slash(path.relative(root, resolved.resolvedFileName));
      if (graph.has(target)) graph.get(relative).add(target);
      const other = featureOf(target);
      let allowed = relative === "main.tsx" && target === "app/bootstrap.tsx";
      if (relative === "main.tsx" && target === "app/bootstrap.ts") allowed = true;
      if (relative.startsWith("app/")) allowed = target.startsWith("app/") || target.startsWith("shared/")
        || (other !== undefined && target === `features/${other}/index.ts`);
      if (relative.startsWith("shared/")) allowed = target.startsWith("shared/");
      if (relative.startsWith("features/")) {
        const own = featureOf(relative);
        allowed = target.startsWith("shared/") || (own !== undefined && own === other)
          || (other !== undefined && target === `features/${other}/index.ts`);
      }
      if (!allowed) violations.push(`${location}: forbidden dependency ${target}`);
    }
  }
  violations.push(...dependencyCycles(graph).map((cycle) => `dependency cycle: ${cycle}`));
  return { violations };
}

function main() {
  const frontend = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
  const configPath = path.join(frontend, "tsconfig.json");
  const config = ts.readConfigFile(configPath, ts.sys.readFile);
  if (config.error) throw new Error(ts.flattenDiagnosticMessageText(config.error.messageText, "\n"));
  const parsed = ts.parseJsonConfigFileContent(config.config, ts.sys, frontend);
  if (parsed.errors.length) throw new Error(parsed.errors.map((error) => ts.flattenDiagnosticMessageText(error.messageText, "\n")).join("\n"));
  const result = checkArchitecture({ sourceRoot: path.join(frontend, "src"), compilerOptions: parsed.options });
  if (result.violations.length) {
    console.error(result.violations.join("\n"));
    process.exitCode = 1;
  } else {
    console.log("Frontend architecture valid; no legacy sources or dependency cycles.");
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(path.resolve(process.argv[1])).href) main();
