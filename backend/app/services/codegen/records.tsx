import { useEffect, useState } from "react";
import { api, ApiError } from "../api/client";
import type { Row } from "../entities";

const fields = __FIELDS__;
const title = __TITLE__;
const columns = fields.map(field => "attr_" + field);
const describe = (row: Row) => columns.map(key => row[key]).join(" · ");
const label = (key: string) => key.replace(/_/g, " ");

export default function Dashboard() {
  const [rows, setRows] = useState<Row[]>([]);
  const [values, setValues] = useState<Row>({});
  const [query, setQuery] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(true);
  useEffect(() => {
    let active = true;
    api.list("entries").then(data => { if (active) setRows(data); })
      .catch(() => { if (active) setMessage("Unable to load records. Try searching again."); })
      .finally(() => { if (active) setBusy(false); });
    return () => { active = false; };
  }, []);

  async function act(action: string) {
    if (busy) return;
    const body = Object.fromEntries(columns.map(key => [key, String(values[key] ?? "").trim()]));
    const identifier = body[columns[0]].toLowerCase();
    if (action !== "search" && (!identifier || (action !== "delete" && Object.values(body).includes("")))) {
      setMessage("Complete all fields");
      return;
    }
    setBusy(true);
    setMessage("");
    try {
      const all = await api.list("entries");
      if (action === "search") {
        const matches = all.filter(row => describe(row).toLowerCase().includes(query.trim().toLowerCase()));
        setRows(matches);
        setMessage(matches.length + (matches.length === 1 ? " result: " : " results: ") + matches.map(describe).join(", "));
        return;
      }
      const current = all.find(row => String(row[columns[0]]).toLowerCase() === identifier);
      if (action === "add") {
        const saved = await api.create("entries", body);
        setMessage("Saved " + describe(saved));
        setRows([saved, ...all]);
      } else if (!current) {
        setMessage("No matching record");
      } else if (action === "update") {
        const edited = await api.update("entries", current.id, body);
        setRows(all.map(row => row.id === edited.id ? edited : row));
        setMessage("Updated " + describe(edited));
      } else if (action === "delete") {
        await api.remove("entries", current.id);
        setRows(all.filter(row => row.id !== current.id));
        setMessage("Deleted " + describe(current));
      }
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "Check your connection and try again.");
    } finally { setBusy(false); }
  }

  return <section className="mx-auto max-w-5xl space-y-6">
    <h1 className="text-3xl font-bold tracking-tight">{title}</h1>
    <div className="space-y-4 rounded-2xl border bg-white p-5 shadow-sm">
      <p className="text-sm text-slate-600">All fields are required. Use the unique {label(fields[0])} to update or delete a record.</p>
      <div className="grid gap-4 sm:grid-cols-2">{fields.map((field, i) =>
        <label key={field} className="text-sm font-semibold capitalize">{label(field)}
          <input data-testid={"field-" + field} maxLength={255} value={values[columns[i]] ?? ""}
            onChange={e => setValues({...values, [columns[i]]: e.target.value})}
            className="mt-1 block w-full rounded-lg border p-2 font-normal" />
        </label>)}</div>
      <div className="flex flex-wrap gap-2">{["add", "update", "delete"].map(action =>
        <button key={action} data-testid={action} disabled={busy} onClick={() => void act(action)}
          className={"rounded-lg px-4 py-2 font-medium capitalize disabled:opacity-50 " +
            (action === "delete" ? "bg-rose-50 text-rose-800" : "bg-indigo-700 text-white")}>{action}</button>)}</div>
    </div>
    <div className="flex gap-2">
      <input aria-label="Find records" data-testid="query" placeholder="Search all fields" value={query}
        className="min-w-0 flex-1 rounded-lg border px-3 py-2" onChange={e => setQuery(e.target.value)} />
      <button data-testid="search" disabled={busy} className="rounded-lg bg-slate-900 px-4 text-white" onClick={() => void act("search")}>Search</button>
    </div>
    <output data-testid="result" aria-live="polite" className="block break-words text-sm">{message}</output>
    <div className="divide-y rounded-xl border bg-white">
      {!rows.length && <p className="p-4 text-slate-500">{busy ? "Loading…" : "No records to display"}</p>}
      {rows.map(row => <button key={row.id} onClick={() => setValues(row)}
        className="block w-full break-words p-4 text-left hover:bg-indigo-50">{describe(row)}</button>)}
    </div>
  </section>;
}
