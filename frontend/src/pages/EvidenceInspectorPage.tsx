import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { AlertTriangle, CheckCircle2, FileSearch } from 'lucide-react';
import { api } from '../api/client';

const STATUS_STYLE: Record<string, string> = {
  supported: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  partially_supported: 'bg-amber-50 text-amber-700 border-amber-200',
  unsupported: 'bg-red-50 text-red-700 border-red-200',
  contradicted: 'bg-rose-50 text-rose-700 border-rose-200',
  insufficient_evidence: 'bg-slate-100 text-slate-700 border-slate-200',
};

export default function EvidenceInspectorPage() {
  const { data: experiments = [] } = useQuery({ queryKey: ['experiments'], queryFn: api.listExperiments });
  const [expId, setExpId] = useState('');
  const activeExpId = expId || experiments[0]?.id || '';
  const { data: results = [] } = useQuery({
    queryKey: ['exp-results', activeExpId],
    queryFn: () => api.getExperimentResults(activeExpId),
    enabled: !!activeExpId,
  });

  const [selectedExecId, setSelectedExecId] = useState('');
  const [activeDocId, setActiveDocId] = useState<string | null>(null);
  const selected = results.find((r: any) => r.id === selectedExecId) || results[0];

  const { data: sourceDoc } = useQuery({
    queryKey: ['doc-preview', activeDocId],
    queryFn: () => api.getDocument(activeDocId!, 'pilot_v1'),
    enabled: !!activeDocId,
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Evidence Verification Inspector</h1>
          <p className="text-sm text-slate-600 mt-1">Audit claim-level evidence mappings, deterministic calculations, contradictions, and source passages.</p>
        </div>
        <select
          value={activeExpId}
          onChange={(e) => { setExpId(e.target.value); setSelectedExecId(''); setActiveDocId(null); }}
          className="text-sm border border-slate-300 rounded-lg px-3 py-1.5 bg-white"
        >
          {experiments.map((e: any) => (
            <option key={e.id} value={e.id}>{e.name}</option>
          ))}
        </select>
      </div>

      {!selected ? (
        <div className="card p-12 text-center text-sm text-slate-500">
          No agent executions available yet. Run an experiment to inspect claim-level evidence verification.
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          {/* Execution Selector */}
          <div className="lg:col-span-3 card p-3 max-h-[650px] overflow-y-auto space-y-1.5">
            {results.map((r: any) => (
              <button
                key={r.id}
                onClick={() => { setSelectedExecId(r.id); setActiveDocId(r.citations?.[0]?.document_id || null); }}
                className={`w-full text-left p-2.5 rounded-lg border text-xs transition ${
                  selected.id === r.id ? 'bg-teal-50 border-teal-300' : 'border-transparent hover:bg-slate-50'
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="font-mono font-semibold text-slate-900">{r.task_id}</span>
                  {r.evaluation?.exact_task_success ? (
                    <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
                  ) : (
                    <AlertTriangle className="w-3.5 h-3.5 text-amber-500" />
                  )}
                </div>
                <div className="text-slate-600 mt-0.5">{r.agent_type}</div>
              </button>
            ))}
          </div>

          {/* Answer + Claims */}
          <div className="lg:col-span-5 space-y-4">
            <div className="card p-5 space-y-3">
              <div className="flex items-center justify-between">
                <span className="font-mono text-xs font-semibold text-navy-900">
                  {selected.task_id} · {selected.agent_type}
                </span>
                <span className={`badge border ${selected.abstained ? 'bg-indigo-50 text-indigo-700 border-indigo-200' : 'bg-slate-100 text-slate-700 border-slate-200'}`}>
                  {selected.abstained ? `abstained (${selected.abstain_scope})` : 'answered'}
                </span>
              </div>
              <p className="text-sm text-slate-800 leading-relaxed">{selected.answer || '(No answer generated)'}</p>
              {selected.numeric_values && Object.keys(selected.numeric_values).length > 0 && (
                <div className="pt-2 border-t border-slate-100 flex flex-wrap gap-2">
                  {Object.entries(selected.numeric_values).map(([k, v]: [string, any]) => (
                    <span key={k} className="px-2.5 py-1 rounded bg-slate-100 text-xs font-mono text-slate-800">
                      {k}: <strong>{String(v)}</strong>
                    </span>
                  ))}
                </div>
              )}
            </div>

            {/* Claims */}
            <div className="card p-4 space-y-2.5">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">Claims & Citations</h3>
              {(selected.claims || []).length === 0 ? (
                <p className="text-xs text-slate-400">No structured claims recorded.</p>
              ) : (
                selected.claims.map((c: any, idx: number) => (
                  <div key={idx} className="p-3 rounded-lg border border-slate-200 bg-slate-50/50 space-y-1.5">
                    <div className="flex items-start justify-between gap-2">
                      <p className="text-xs text-slate-800">{c.claim}</p>
                      <span className={`badge border shrink-0 ${STATUS_STYLE[c.verification_status] || STATUS_STYLE.insufficient_evidence}`}>
                        {c.verification_status}
                      </span>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {(c.evidence || []).map((e: any, ei: number) => (
                        <button
                          key={ei}
                          onClick={() => setActiveDocId(e.document_id)}
                          className="text-[11px] font-mono px-2 py-0.5 rounded bg-white border border-slate-300 text-teal-700 hover:bg-teal-50"
                        >
                          {e.document_id}##{e.section}
                        </button>
                      ))}
                    </div>
                  </div>
                ))
              )}

              {(selected.citations || []).length > 0 && (
                <div className="pt-2 border-t border-slate-100">
                  <div className="text-[11px] font-semibold text-slate-500 mb-1.5">All Citations (click to inspect source)</div>
                  <div className="flex flex-wrap gap-1.5">
                    {selected.citations.map((cit: any, ci: number) => (
                      <button
                        key={ci}
                        onClick={() => setActiveDocId(cit.document_id)}
                        className="text-[11px] font-mono px-2 py-0.5 rounded bg-teal-50 border border-teal-200 text-teal-800 hover:bg-teal-100"
                      >
                        <FileSearch className="w-3 h-3 inline mr-1" />
                        {cit.document_id}##{cit.section}
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* Source Passage Viewer */}
          <div className="lg:col-span-4 card p-5">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500 mb-3">Source Document Passage</h3>
            {sourceDoc ? (
              <div className="space-y-3">
                <div className="text-sm font-semibold text-slate-900">{sourceDoc.document_id}</div>
                <pre className="whitespace-pre-wrap text-xs bg-amber-50/60 border border-amber-200 rounded-lg p-3.5 font-mono leading-relaxed text-slate-800">
                  {sourceDoc.content}
                </pre>
              </div>
            ) : (
              <div className="h-48 flex items-center justify-center text-xs text-slate-400 text-center">
                Click any citation badge to inspect the supporting source document passage.
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
