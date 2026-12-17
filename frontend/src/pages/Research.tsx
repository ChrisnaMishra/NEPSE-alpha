import { useState, type FormEvent } from "react";
import { api } from "../api";
import { Card, ErrorBox, useMarket } from "../components/ui";
import { MLLab } from "../components/MLLab";

interface Msg { role: "user" | "assistant"; text: string; sources?: { symbol: string; data_status?: string; as_of?: string }[] }
const EXAMPLES = ["Which stocks are showing strong momentum?", "Analyse my portfolio risk", "Why DEMO-USTECH", "Compare DEMO-INIT DEMO-INBANK"];

function Assistant() {
  const { market } = useMarket();
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [q, setQ] = useState("");
  const [err, setErr] = useState<unknown>();
  const [busy, setBusy] = useState(false);
  async function ask(question: string) {
    if (!question.trim()) return;
    setMsgs((m) => [...m, { role: "user", text: question }]); setQ(""); setBusy(true); setErr(undefined);
    try {
      const r = await api.post<{ answer: string; sources: Msg["sources"] }>("/assistant/ask", { question, market });
      setMsgs((m) => [...m, { role: "assistant", text: r.answer, sources: r.sources }]);
    } catch (x) { setErr(x); } finally { setBusy(false); }
  }
  return (
    <Card title="Research assistant (local · answers only from stored data · no LLM configured)">
      <div className="flex flex-wrap gap-2 mb-3">{EXAMPLES.map((e) => <button key={e} className="btn-ghost text-xs" onClick={() => ask(e)}>{e}</button>)}</div>
      <div className="space-y-2 min-h-60 max-h-[60vh] overflow-y-auto mb-3">
        {msgs.map((m, i) => (
          <div key={i} className={`rounded px-3 py-2 whitespace-pre-wrap ${m.role === "user" ? "bg-ink-800 ml-16" : "bg-ink-850 border border-ink-800 mr-16"}`}>
            {m.text}
            {m.sources?.length ? <div className="text-[10px] text-ink-500 mt-1">Sources: {m.sources.map((s) => `${s.symbol}${s.data_status ? ` (${s.data_status}${s.as_of ? `, ${s.as_of}` : ""})` : ""}`).join(", ")}</div> : null}
          </div>
        ))}
      </div>
      <ErrorBox error={err} />
      <form className="flex gap-2" onSubmit={(e: FormEvent) => { e.preventDefault(); ask(q); }}>
        <input className="input flex-1" maxLength={1000} placeholder="Ask about stored data…" value={q} onChange={(e) => setQ(e.target.value)} />
        <button className="btn" disabled={busy}>Ask</button>
      </form>
    </Card>
  );
}

export default function Research() {
  const [tab, setTab] = useState<"assistant" | "ml">("assistant");
  return (
    <div className="space-y-3">
      <div className="flex rounded border border-ink-700 overflow-hidden w-fit">
        {([["assistant", "Research assistant"], ["ml", "ML Lab"]] as const).map(([k, l]) => (
          <button key={k} onClick={() => setTab(k)} className={`px-3 py-1 text-xs ${tab === k ? "bg-accent text-white" : "text-ink-300 hover:bg-ink-800"}`}>{l}</button>
        ))}
      </div>
      {tab === "assistant" ? <Assistant /> : <MLLab />}
    </div>
  );
}
