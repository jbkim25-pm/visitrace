// 시험용 DB — 이 PC의 메모리에서만 도는 진짜 PostgreSQL(PGlite)에 db/ 의 표 구조를 그대로 만들고,
// Supabase 와 같은 방식(REST)으로 응답한다. 끄면 모두 사라지며 운영 DB에는 연결하지 않는다.
//   node testdb/server.mjs [포트]
import { createServer } from "node:http";
import { readFileSync, readdirSync } from "node:fs";
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";

const require = createRequire(new URL("../frontend/package.json", import.meta.url));
const load = (name) => import(pathToFileURL(require.resolve(name)).href);
const { PGlite } = await load("@electric-sql/pglite");
const { pgcrypto } = await load("@electric-sql/pglite/contrib/pgcrypto");

const dbDir = new URL("../db/", import.meta.url);
const pg = await PGlite.create({ extensions: { pgcrypto } });
await pg.exec(readFileSync(new URL("schema.sql", dbDir), "utf8"));
for (const f of readdirSync(new URL("migrations/", dbDir)).sort()) await pg.exec(readFileSync(new URL("migrations/" + f, dbDir), "utf8"));

const OPS = { eq: "=", neq: "<>", gt: ">", gte: ">=", lt: "<", lte: "<=" };
const id = (s) => { if (!/^[a-z_]+$/.test(s)) throw Object.assign(new Error("bad identifier " + s), { code: "42601" }); return `"${s}"`; };
const types = {};
for (const r of (await pg.query("select table_name t, column_name c, data_type d from information_schema.columns where table_schema='public'")).rows)
  (types[r.t] ??= {})[r.c] = r.d;

function where(params, args) {
  const out = [];
  for (const [k, v] of params) {
    if (["select", "order", "limit", "offset", "columns", "on_conflict"].includes(k)) continue;
    const dot = v.indexOf("."), op = v.slice(0, dot), value = v.slice(dot + 1);
    if (op === "in") {
      const list = value.slice(1, -1).split(",").map((x) => x.replace(/^"|"$/g, ""));
      out.push(`${id(k)}::text in (${list.map((x) => `$${args.push(x)}`).join(",")})`);
    } else if (OPS[op]) out.push(`${id(k)} ${OPS[op]} $${args.push(value)}`);
    else throw new Error("unsupported filter " + op);
  }
  return out.length ? " where " + out.join(" and ") : "";
}
const cell = (table, c, v) => (types[table]?.[c] === "jsonb" && v !== null ? JSON.stringify(v) : v);
// PostgREST 처럼 DB가 직접 만든 JSON 을 돌려준다(날짜와 숫자 모양이 운영과 같아지도록).
const asJson = (sql) => `with q as (${sql}) select coalesce(json_agg(q), '[]')::text as j from q`;

async function handle(req, body) {
  const url = new URL(req.url, "http://x"), table = url.pathname.replace("/rest/v1/", ""), t = id(table), args = [];
  if (!types[table]) return [404, { code: "42P01", message: "no table" }];
  const p = [...url.searchParams], get = (k) => url.searchParams.get(k);
  let sql;
  if (req.method === "GET") {
    sql = `select * from ${t}` + where(p, args);
    if (get("order")) sql += " order by " + get("order").split(",").map((o) => { const [c, d] = o.split("."); return id(c) + (d === "desc" ? " desc" : " asc"); }).join(", ");
    if (get("limit")) sql += ` limit ${Number(get("limit"))}`;
  } else if (req.method === "POST") {
    const rows = [].concat(JSON.parse(body)), cols = [...new Set(rows.flatMap(Object.keys))];
    sql = `insert into ${t} (${cols.map(id)}) values ` + rows.map((r) => `(${cols.map((c) => `$${args.push(cell(table, c, r[c] ?? null))}`)})`).join(",") + " returning *";
  } else if (req.method === "PATCH") {
    const row = JSON.parse(body), set = Object.keys(row).map((c) => `${id(c)} = $${args.push(cell(table, c, row[c]))}`);
    sql = `update ${t} set ${set}` + where(p, args) + " returning *";
  } else if (req.method === "DELETE") sql = `delete from ${t}` + where(p, args) + " returning *";
  const j = (await pg.query(asJson(sql), args)).rows[0].j;
  return [req.method === "POST" ? 201 : 200, j];
}

const port = Number(process.argv[2] || 54399);
createServer((req, res) => {
  let body = "";
  req.setEncoding("utf8").on("data", (c) => (body += c)).on("end", async () => {
    let out;
    try { out = await handle(req, body); } catch (e) { out = [e.code === "23505" ? 409 : 400, { code: e.code ?? "", message: e.message, details: null, hint: null }]; }
    res.writeHead(out[0], { "content-type": "application/json" }).end(typeof out[1] === "string" ? out[1] : JSON.stringify(out[1]));
  });
}).listen(port, "127.0.0.1", () => console.log("ready " + port));
