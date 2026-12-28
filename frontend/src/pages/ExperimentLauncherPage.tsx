import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useMutation, useQuery } from '@tanstack/react-query';
import { Play } from 'lucide-react';
import { api } from '../api/client';

const ALL_AGENTS = [
  { id: 'baseline_rag', label: 'Agent A — Baseline RAG' },
  { id: 'tool_agent', label: 'Agent B — Tool-Using Financial Agent' },
  { id: 'evidence_verified', label: 'Agent C — Evidence-Verified Agent' },
];

export default function ExperimentLauncherPage() {
  const navigate = useNavigate();
  const { data: modelsInfo } = useQuery({ queryKey: ['models'], queryFn: api.getModels });

  const [name, setName] = useState('Pilot Benchmark — A vs B vs C');
  const [split, setSplit] = useState<'all' | 'dev' | 'held_out'>('all');
  const [selectedAgents, setSelectedAgents] = useState<string[]>(['baseline_rag', 'tool_agent', 'evidence_verified']);
  const [modelName, setModelName] = useState('');
  const [strategy, setStrategy] = useState<'hybrid' | 'semantic' | 'keyword'>('hybrid');
  const [topK, setTopK] = useState(5);
  const [repetitions, setRepetitions] = useState(1);
  const [seed, setSeed] = useState(42);
  const [verificationEnabled, setVerificationEnabled] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const toggleAgent = (id: string) => {
    setSelectedAgents((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const launchMut = useMutation({
    mutationFn: async () => {
      const exp = await api.createExperiment({
        name,
        dataset_id: 'pilot_v1',
        agent_types: selectedAgents,
        split,
        model_name: modelName || modelsInfo?.default_model || 'llama3.1:8b',
        retrieval_strategy: strategy,
        top_k: topK,
        repetitions,
        random_seed: seed,
        verification_enabled: verificationEnabled,
      });
      await api.startExperiment(exp.id);
      return exp;
    },
    onSuccess: (exp) => navigate(`/monitor?experiment=${exp.id}`),
    onError: (err: Error) => setError(err.message),
  });

  return (
    <div className="space-y-6 max-w-3xl">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Experiment Launcher</h1>
        <p className="text-sm text-slate-600 mt-1">Configure and launch a reproducible benchmark evaluation run against local Ollama models.</p>
      </div>

      <div className="card p-6 space-y-5">
        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1.5">Experiment Name</label>
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500"
          />
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-2">Agent Architectures</label>
          <div className="space-y-2">
            {ALL_AGENTS.map((a) => (
              <label key={a.id} className="flex items-center gap-2.5 text-sm text-slate-800 cursor-pointer">
                <input
                  type="checkbox"
                  checked={selectedAgents.includes(a.id)}
                  onChange={() => toggleAgent(a.id)}
                  className="rounded border-slate-300 text-teal-600 focus:ring-teal-500"
                />
                {a.label}
              </label>
            ))}
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1.5">Local Ollama Model</label>
            <select
              value={modelName || modelsInfo?.default_model || ''}
              onChange={(e) => setModelName(e.target.value)}
              className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white"
            >
              {(modelsInfo?.models || []).map((m) => (
                <option key={m} value={m}>{m}</option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1.5">Company-Disjoint Split</label>
            <select
              value={split}
              onChange={(e) => setSplit(e.target.value as any)}
              className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white"
            >
              <option value="all">All (15 tasks · C1–C5)</option>
              <option value="dev">Development (9 tasks · C1–C3)</option>
              <option value="held_out">Held-Out (6 tasks · C4–C5)</option>
            </select>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1.5">Retrieval Strategy</label>
            <select
              value={strategy}
              onChange={(e) => setStrategy(e.target.value as any)}
              className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white"
            >
              <option value="hybrid">Hybrid (RRF: Semantic + BM25)</option>
              <option value="semantic">Semantic (Dense Embeddings)</option>
              <option value="keyword">Keyword (BM25)</option>
            </select>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1.5">Top-K Retrieval Depth</label>
            <input
              type="number"
              min={1}
              max={20}
              value={topK}
              onChange={(e) => setTopK(Number(e.target.value))}
              className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1.5">Repetitions</label>
            <input
              type="number"
              min={1}
              max={5}
              value={repetitions}
              onChange={(e) => setRepetitions(Number(e.target.value))}
              className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1.5">Random Seed</label>
            <input
              type="number"
              value={seed}
              onChange={(e) => setSeed(Number(e.target.value))}
              className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"
            />
          </div>
        </div>

        <label className="flex items-center gap-2.5 text-sm text-slate-700 cursor-pointer">
          <input
            type="checkbox"
            checked={verificationEnabled}
            onChange={(e) => setVerificationEnabled(e.target.checked)}
            className="rounded border-slate-300 text-teal-600 focus:ring-teal-500"
          />
          Enable verification loop on Agent C (uncheck for ablation study)
        </label>

        {error && <div className="text-xs text-red-600 bg-red-50 border border-red-200 rounded-lg p-3">{error}</div>}

        <button
          disabled={selectedAgents.length === 0 || launchMut.isPending}
          onClick={() => launchMut.mutate()}
          className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-navy-900 text-white text-sm font-medium hover:bg-navy-800 disabled:opacity-50"
        >
          <Play className="w-4 h-4" />
          {launchMut.isPending ? 'Starting...' : 'Create & Start Experiment'}
        </button>
      </div>
    </div>
  );
}
