// Use the same TypeScript parser as the product build, including JSX and arrow functions.
const fs = require("node:fs");
const ts = require("../frontend/node_modules/typescript");
const rows = [];
function scan(path) {
  if (fs.statSync(path).isDirectory()) {
    for (const item of fs.readdirSync(path).sort()) scan(path + "/" + item);
    return;
  }
  if (!/\.(tsx?|jsx?)$/.test(path) || path.endsWith(".d.ts")) return;
  const src = ts.createSourceFile(path, fs.readFileSync(path, "utf8"), ts.ScriptTarget.Latest, true);
  if (src.parseDiagnostics.length) throw Error("Invalid syntax in " + path);
  const line = pos => src.getLineAndCharacterOfPosition(pos).line + 1;
  function walk(node, scope) {
    if (ts.isFunctionLike(node) && node.body) {
      const start = line(node.getStart(src));
      const name = node.name?.getText(src) || node.parent.name?.getText(src) || "callback@" + start;
      scope = [...scope, name];
      let branches = 0;
      function count(n) {
        if (ts.isIfStatement(n) || ts.isConditionalExpression(n) || ts.isCaseClause(n) ||
            ts.isIterationStatement(n, false) || ts.isCatchClause(n) ||
            (ts.isBinaryExpression(n) && ["||", "&&", "??"].includes(n.operatorToken.getText(src)))) branches++;
        ts.forEachChild(n, count);
      }
      count(node.body);
      rows.push([path, scope.join("."), start, line(node.end) - start + 1, branches,
        node.body.getText(src).includes("Promise.all") ? "review parallel request bounds" : "", ""]);
    }
    ts.forEachChild(node, child => walk(child, scope));
  }
  walk(src, []);
}
for (const dir of ["app", "components", "hooks", "lib", "store", "types"]) scan("frontend/" + dir);
scan("docker/opencode");
process.stdout.write(JSON.stringify(rows));
