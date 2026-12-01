/** Frontend boundaries. Legacy sources remain transitional until A12. */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import ts from "typescript";

// Remove this single type edge when A10 moves the utility contracts.
export const TRANSITIONAL_IMPORTS = [{
  source: "features/utilities/lib/payments.ts",
  target: "types.ts",
  typeOnly: true,
  until: "A10",
}];

const slash = (value) => value.split(path.sep).join("/");
const featureOf = (value) => /^features\/([^/]+)\//.exec(value)?.[1];
const migrated = (value) => /^(app|features|shared)\//.test(value);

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

export function checkArchitecture({ sourceRoot, compilerOptions, exemptions = TRANSITIONAL_IMPORTS }) {
  const root = path.resolve(sourceRoot);
  const violations = [];
  const transitions = [];
  const files = ts.sys.readDirectory(root, [".ts", ".tsx"], ["**/node_modules/**"]);
  for (const filename of files) {
    const relative = slash(path.relative(root, filename));
    if (!migrated(relative)) continue;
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
        // External runtime packages and assets are left to TypeScript/Vite.
        const alias = Object.keys(compilerOptions.paths ?? {}).some((key) => reference.specifier.startsWith(key.split("*")[0]));
        if ((reference.specifier.startsWith(".") || alias) && !/\.(css|svg|png|jpg|webp)$/.test(reference.specifier)) {
          violations.push(`${location}: unresolved local dependency ${reference.specifier}`);
        }
        continue;
      }
      if (resolved.isExternalLibraryImport) continue;
      const target = slash(path.relative(root, resolved.resolvedFileName));
      const exception = exemptions.find((entry) => entry.source === relative && entry.target === target
        && entry.typeOnly === reference.typeOnly);
      if (exception) {
        transitions.push(`${location} -> ${target} (${exception.until})`);
        continue;
      }
      let allowed = relative.startsWith("app/") && !target.startsWith("../");
      if (relative.startsWith("shared/")) allowed = target.startsWith("shared/");
      if (relative.startsWith("features/")) {
        const own = featureOf(relative);
        const other = featureOf(target);
        allowed = target.startsWith("shared/") || (own !== undefined && own === other)
          || (other !== undefined && target === `features/${other}/index.ts`);
      }
      if (!allowed) violations.push(`${location}: forbidden dependency ${target}`);
    }
  }
  return { violations, transitions };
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
    console.log(`Frontend architecture valid; ${result.transitions.length} explicit transitional import(s).`);
    result.transitions.forEach((entry) => console.log(`  ${entry}`));
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(path.resolve(process.argv[1])).href) main();
