import { useState } from "react";
import { api } from "../api";
import { ActionBadge, Card, Empty, ErrorBox, useAsync, useMarket } from "../components/ui";
import { SymbolPicker } from "../components/SymbolPicker";

interface Report { role: string; findings: string; evidence: string[]; risks: string[]; data_limitations: string[]; recommendation: string }
interface Team { agents: Report[]; final: Report; llm_used: boolean }

function ReportCard({ r, final }: { r: Report; final?: boolean }) {
  return (
    <Card title={r.role} right={<ActionBadge action={r.recommendation} />} className={final ? "border-accent/60" : ""}>
      <p className="mb-2">{r.findings}</p>
      {[["Evidence", r.evidence], ["Risks", r.risks], ["Data limitations", r.data_limitations]].map(([l, xs]) =>
        (xs as string[]).length ? <div key={l as string} className="text-xs mb-1"><b className="text-ink-300">{l as string}:</b> {(xs as string[]).join(" · ")}</div> : null)}
    </Card>
  );
}

export default function Analysts() {
  const { market } = useMarket();
  const [sym, setSym] = useState("");
  const team = useAsync(() => (sym ? api.get<Team>(`/analysts/${market}/${sym}`) : Promise.resolve(undefined)), [market, sym]);
  return (
    <div className="space-y-3">
      <Card title="AI Analyst Team">
        <div className="flex gap-2 items-center"><SymbolPicker value={sym} onChange={setSym} />
          <span className="text-[11px] text-ink-500">Seven deterministic analyst roles. No LLM is used (none configured). The final analyst applies its own vetoes.</span></div>
      </Card>
      <ErrorBox error={team.error} />
      {!sym && <Empty>Choose a symbol to run the analyst workflow.</Empty>}
      {team.data && (
        <>
          <ReportCard r={team.data.final} final />
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">{team.data.agents.map((a) => <ReportCard key={a.role} r={a} />)}</div>
        </>
      )}
    </div>
  );
}
