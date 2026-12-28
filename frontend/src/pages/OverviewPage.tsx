import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { ArrowRight, CheckCircle2, Database, FileText, Layers, Play, ShieldCheck, AlertTriangle } from 'lucide-react';
import { api, fmtPct } from '../api/client';

const WORKFLOW = [
  'Financial Documents',
  'Hybrid Retrieval',
  'AI Agents (A / B / C)',
  'Evidence Verification',
  'Isolated Evaluation',
  'Research Results',
];

export default function OverviewPage() {
  const { data: status } = useQuery({ queryKey: ['system-status'], queryFn: api.getSystemStatus });
  const { data: datasets = [] } = useQuery({ queryKey: ['datasets'], queryFn: api.listDatasets });
  const { data: experiments = [] } = useQuery({ queryKey: ['experiments'], queryFn: api.listExperiments });

  const ds = datasets[0];
  const completed = experiments.filter((e: any) => e.status === 'completed' || e.status === 'partially_completed');
  const latest = completed[0];
  const byAgent = latest?.aggregate_metrics?.by_agent || {};

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <span className="badge bg-teal-50 text-teal-700 border border-teal-200 mb-2">
            AI Research Fellowship Prototype
          </span>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            FinTrace-Bench: Evidence-Grounded Evaluation of AI Agents
          </h1>
          <p className="text-sm text-slate-600 mt-1 max-w-3xl">
            Evaluating whether structured tool use and claim-level evidence verification improve accuracy,
            reconciliation, citation reliability, and abstention in long-horizon financial due diligence.
          </p>
        </div>
        <div className="flex gap-2">
          <Link
            to="/experiments/new"
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-navy-900 text-white text-sm font-medium hover:bg-navy-800 transition"
          >
            <Play className="w-4 h-4" /> Launch Experiment
          </Link>
          <Link
            to="/dataset"
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-white border border-slate-300 text-slate-700 text-sm font-medium hover:bg-slate-50 transition"
          >
            <Database className="w-4 h-4" /> Explore Dataset
          </Link>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard label="Fictional Companies" value={ds ? ds.company_count : '—'} sub="3 dev / 2 held-out" icon={Layers} />
        <StatCard label="Financial Documents" value={ds ? ds.document_count : '—'} sub="Markdown FY2025 corpus" icon={FileText} />
        <StatCard label="Benchmark Tasks" value={ds ? ds.task_count : '—'} sub="3 reasoning families" icon={Database} />
        <StatCard label="Completed Experiments" value={completed.length} sub={`${experiments.length} total runs logged`} icon={ShieldCheck} />
      </div>

      {/* Research Workflow */}
      <div className="card p-5">
        <h2 className="text-sm font-semibold text-slate-800 mb-4">Research Evaluation Pipeline</h2>
        <div className="flex flex-wrap items-center gap-2">
          {WORKFLOW.map((step, i) => (
            <div key={step} className="flex items-center gap-2">
              <div className="px-3.5 py-2 rounded-lg bg-slate-50 border border-slate-200 text-xs font-medium text-slate-700">
                <span className="text-teal-600 font-semibold mr-1.5">{i + 1}.</span>
                {step}
              </div>
              {i < WORKFLOW.length - 1 && <ArrowRight className="w-4 h-4 text-slate-400" />}
            </div>
          ))}
        </div>
      </div>

      {/* Validation & Runtime Status */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="card p-5 space-y-3">
          <h2 className="text-sm font-semibold text-slate-800">Dataset & Integrity Status</h2>
          {ds ? (
            <div className="space-y-2 text-sm">
              <div className="flex items-center gap-2">
                {ds.validation_status === 'invalid' ? (
                  <AlertTriangle className="w-4 h-4 text-red-500" />
                ) : (
                  <CheckCircle2 className="w-4 h-4 text-teal-600" />
                )}
                <span className="font-medium text-slate-800">{ds.name}</span>
                <span className="badge bg-amber-50 text-amber-700 border border-amber-200">
                  {ds.validation_status}
                </span>
              </div>
              <p className="text-xs text-slate-500 font-mono truncate">SHA-256: {ds.content_hash}</p>
              <p className="text-xs text-slate-600">
                Ground-truth records are stored in an isolated evaluator-only table and never indexed into vector storage or exposed to MCP tools.
              </p>
            </div>
          ) : (
            <p className="text-sm text-slate-500">No dataset ingested yet. Go to Dataset Explorer to ingest the pilot corpus.</p>
          )}
        </div>

        <div className="card p-5 space-y-3">
          <h2 className="text-sm font-semibold text-slate-800">Local Runtime (Zero-Cost)</h2>
          <div className="space-y-2 text-sm">
            <div className="flex items-center justify-between">
              <span className="text-slate-600">Ollama Status</span>
              <span className={`badge ${status?.ollama_connected ? 'bg-emerald-50 text-emerald-700 border border-emerald-200' : 'bg-red-50 text-red-700 border border-red-200'}`}>
                {status?.ollama_connected ? 'Connected' : 'Unavailable'}
              </span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-600">Default Model</span>
              <span className="font-mono text-xs text-slate-800">{status?.default_llm_model || '—'}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-600">Installed Local Models</span>
              <span className="text-xs font-medium text-slate-700">{status?.installed_models?.length ?? 0} models</span>
            </div>
          </div>
        </div>
      </div>

      {/* Latest Real Results */}
      <div className="card p-5">
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-sm font-semibold text-slate-800">Latest Experiment Results</h2>
          {latest && (
            <Link to="/compare" className="text-xs font-medium text-teal-700 hover:underline">
              Open comparison →
            </Link>
          )}
        </div>
        {latest && Object.keys(byAgent).length > 0 ? (
          <div className="overflow-x-auto">
            <p className="text-xs text-slate-500 mb-3">
              Experiment: <span className="font-medium text-slate-700">{latest.name}</span> ({latest.model_name}, {latest.retrieval_strategy}, top_k={latest.top_k})
            </p>
            <table className="w-full text-sm text-left">
              <thead>
                <tr className="border-b border-slate-200 text-xs text-slate-500">
                  <th className="py-2 pr-4">Agent</th>
                  <th className="py-2 pr-4">Exact Success</th>
                  <th className="py-2 pr-4">Numeric Accuracy</th>
                  <th className="py-2 pr-4">Citation Recall</th>
                  <th className="py-2 pr-4">Abstention Acc.</th>
                  <th className="py-2 pr-4">Avg Latency</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(byAgent).map(([agent, m]: [string, any]) => (
                  <tr key={agent} className="border-b border-slate-100">
                    <td className="py-2 pr-4 font-mono text-xs font-medium text-slate-800">{agent}</td>
                    <td className="py-2 pr-4">{fmtPct(m.exact_task_success?.mean)}</td>
                    <td className="py-2 pr-4">{fmtPct(m.numeric_accuracy?.mean)}</td>
                    <td className="py-2 pr-4">{fmtPct(m.citation_recall?.mean)}</td>
                    <td className="py-2 pr-4">{fmtPct(m.abstention_accuracy?.mean)}</td>
                    <td className="py-2 pr-4">{m.latency_ms?.mean != null ? `${Math.round(m.latency_ms.mean)} ms` : 'N/A'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="py-8 text-center text-sm text-slate-500">
            No completed experiments recorded yet. Launch an experiment to populate real benchmark metrics.
          </div>
        )}
      </div>

      <div className="rounded-lg border border-amber-200 bg-amber-50/70 px-4 py-3 text-xs text-amber-900">
        <strong>Research Disclaimer:</strong> The included pilot dataset is synthetic (`n = 15` templated tasks across 5 fictional companies) and is not expert-validated. Results from this pilot are exploratory and not statistically conclusive.
      </div>
    </div>
  );
}

function StatCard({ label, value, sub, icon: Icon }: { label: string; value: any; sub: string; icon: any }) {
  return (
    <div className="card p-5">
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium text-slate-500">{label}</span>
        <Icon className="w-4 h-4 text-teal-600" />
      </div>
      <div className="text-2xl font-bold text-slate-900 mt-2">{value}</div>
      <div className="text-xs text-slate-500 mt-1">{sub}</div>
    </div>
  );
}
