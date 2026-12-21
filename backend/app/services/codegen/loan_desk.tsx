import { useEffect, useState } from "react";
import { api, ApiError } from "../api/client";
import type { Row } from "../entities";

export default function Dashboard() {
  const [loans, setLoans] = useState<Row[]>([]);
  const [busy, setBusy] = useState(false);
  const [page, setPage] = useState("lend");
  const [messages, setMessages] = useState<Record<string,string>>({});
  const [problem, setProblem] = useState("");
  const refresh = async () => {
    const rows = await api.list("loans");
    setLoans(rows);
    setProblem("");
    return rows;
  };
  useEffect(() => { refresh().catch(() => setProblem("Cannot load loans. Please refresh.")); }, []);
  const controls = [
    { id: "lend", title: "Lend equipment", fields: [["asset-tag", "Asset tag"], ["borrower", "Borrower name"]], result: "loan-status" },
    { id: "search", title: "Search", fields: [["search-tag", "Find by asset tag"]], result: "search-result" },
    { id: "return", title: "Return", fields: [["return-tag", "Tag to return"]], result: "return-status" }
  ];
  const act = async (id: string, form: HTMLFormElement) => {
    if (busy) return;
    const data = new FormData(form);
    const tag = String(data.get(id === "lend" ? "asset-tag" : id + "-tag") || "").trim();
    const borrower = String(data.get("borrower") || "").trim();
    const show = (text: string) => setMessages({[id]: text});
    if (!tag || (id === "lend" && !borrower)) return show("Complete all fields");
    setBusy(true);
    setMessages({});
    try {
      if (id === "lend") {
        const saved = await api.create("loans", {tag, borrower});
        show("Saved " + saved.tag + " " + saved.borrower);
        form.reset();
      } else {
        const loan = (await refresh()).find(row => row.tag.toLowerCase() === tag.toLowerCase());
        if (!loan) return show("0 results. No active checkout.");
        if (id === "search") return show(loan.tag + " - " + loan.borrower + " - Checked out");
        await api.remove("loans", loan.id);
        show(loan.tag + " returned. Available for lending.");
        form.reset();
      }
      await refresh().catch(() => setProblem("Saved. Refresh to update the list."));
    } catch (error) {
      show(error instanceof ApiError ? error.message : "Service unavailable. Check the list before retrying.");
    } finally { setBusy(false); }
  };
  return <section className="mx-auto max-w-4xl space-y-6">
    <h1 className="text-2xl font-bold text-slate-900">Equipment desk</h1>
    <nav className="flex flex-wrap gap-2">
      {["lend", "search"].map(tab => <button key={tab} type="button"
        data-testid={tab === "lend" ? "nav-lend-equipment" : "nav-search-and-return"}
        aria-pressed={page === tab} onClick={() => setPage(tab)}
        className={"rounded-lg px-4 py-2 font-semibold " + (page === tab ? "bg-indigo-700 text-white" : "bg-white text-slate-700")}>
        {tab === "lend" ? "Lend equipment" : "Search and return"}</button>)}
    </nav>
    {problem && <p role="alert">{problem}</p>}
    <div className="grid gap-4 sm:grid-cols-2">
      {controls.filter(c => page === "lend" ? c.id === page : c.id !== "lend").map(c =>
        <form className="rounded-2xl bg-white p-5 shadow-sm space-y-4" key={c.id}
          onSubmit={e => {e.preventDefault(); void act(c.id, e.currentTarget);}}>
          {c.fields.map(([field,label]) => <label key={field} className="block font-medium">{label}
            <input data-testid={field} name={field} maxLength={255} className="mt-2 block w-full rounded-lg border p-3" /></label>)}
          <button disabled={busy} data-testid={c.id} className="rounded-lg bg-indigo-700 px-4 py-2 text-white disabled:opacity-50">{c.title}</button>
          <output className="block break-words" aria-live="polite" data-testid={c.result}>{messages[c.id]}</output>
        </form>)}
    </div>
    <h2 className="font-semibold">My active loans ({loans.length})</h2>
    <ul className="divide-y rounded-2xl bg-white px-5">{loans.map(row =>
      <li key={row.id} className="flex flex-wrap justify-between gap-2 py-3"><strong>{row.tag}</strong>{row.borrower}</li>)}</ul>
  </section>;
}
