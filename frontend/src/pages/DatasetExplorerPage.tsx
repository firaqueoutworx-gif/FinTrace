import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { RefreshCw, Search, CheckCircle2, FileText } from 'lucide-react';
import { api } from '../api/client';

export default function DatasetExplorerPage() {
  const qc = useQueryClient();
  const [companyFilter, setCompanyFilter] = useState('');
  const [typeFilter, setTypeFilter] = useState('');
  const [searchQ, setSearchQ] = useState('');
  const [selectedDocId, setSelectedDocId] = useState<string | null>(null);

  const { data: dataset } = useQuery({ queryKey: ['dataset', 'pilot_v1'], queryFn: () => api.getDataset('pilot_v1') });
  const { data: companies = [] } = useQuery({ queryKey: ['companies', 'pilot_v1'], queryFn: () => api.listCompanies('pilot_v1') });
  const { data: docs = [] } = useQuery({
    queryKey: ['documents', 'pilot_v1', companyFilter, typeFilter, searchQ],
    queryFn: () => api.listDocuments('pilot_v1', { company_id: companyFilter || undefined, document_type: typeFilter || undefined, q: searchQ || undefined }),
  });
  const { data: docDetail } = useQuery({
    queryKey: ['document', selectedDocId],
    queryFn: () => api.getDocument(selectedDocId!, 'pilot_v1'),
    enabled: !!selectedDocId,
  });

  const ingestMut = useMutation({
    mutationFn: () => api.ingestDataset({ dataset_id: 'pilot_v1', name: 'FinTrace-Bench Pilot v1.0', index_vectors: true }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['dataset'] });
      qc.invalidateQueries({ queryKey: ['companies'] });
      qc.invalidateQueries({ queryKey: ['documents'] });
      qc.invalidateQueries({ queryKey: ['datasets'] });
    },
  });

  const validateMut = useMutation({
    mutationFn: () => api.validateDataset('pilot_v1'),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['dataset'] }),
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Dataset Explorer</h1>
          <p className="text-sm text-slate-600 mt-1">Inspect synthetic fictional companies, FY2025 financial documents, and validation checks.</p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={() => validateMut.mutate()}
            className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg bg-white border border-slate-300 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            <CheckCircle2 className="w-4 h-4 text-teal-600" />
            {validateMut.isPending ? 'Validating...' : 'Validate'}
          </button>
          <button
            onClick={() => ingestMut.mutate()}
            className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg bg-navy-900 text-white text-sm font-medium hover:bg-navy-800"
          >
            <RefreshCw className={`w-4 h-4 ${ingestMut.isPending ? 'animate-spin' : ''}`} />
            {ingestMut.isPending ? 'Ingesting...' : 'Re-Ingest & Index'}
          </button>
        </div>
      </div>

      {/* Company Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
        {companies.map((c: any) => (
          <button
            key={c.company_id}
            onClick={() => setCompanyFilter(companyFilter === c.company_id ? '' : c.company_id)}
            className={`card p-4 text-left transition ${companyFilter === c.company_id ? 'ring-2 ring-teal-500 border-teal-500' : 'hover:border-slate-300'}`}
          >
            <div className="flex items-center justify-between">
              <span className="font-mono text-xs font-semibold text-teal-700">{c.company_id}</span>
              <span className={`badge ${c.split === 'held_out' ? 'bg-indigo-50 text-indigo-700' : 'bg-slate-100 text-slate-700'}`}>
                {c.split}
              </span>
            </div>
            <div className="text-sm font-semibold text-slate-900 mt-2">{c.name}</div>
            <div className="text-[11px] text-slate-500 mt-1">{c.currency} {c.units} · synthetic</div>
          </button>
        ))}
      </div>

      {/* Validation summary */}
      {dataset?.validation_report && (
        <div className="card p-4 text-xs space-y-1.5">
          <div className="font-semibold text-slate-800">
            Validation Report: <span className="text-teal-700">{dataset.validation_report.status}</span>
            {' '}({dataset.validation_report.errors?.length || 0} errors, {dataset.validation_report.warnings?.length || 0} warnings)
          </div>
          {dataset.validation_report.warnings?.map((w: string, i: number) => (
            <div key={i} className="text-amber-700">• {w}</div>
          ))}
        </div>
      )}

      {/* Explorer Split */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-5 card p-4 space-y-3">
          <div className="flex gap-2">
            <div className="relative flex-1">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
              <input
                value={searchQ}
                onChange={(e) => setSearchQ(e.target.value)}
                placeholder="Search document content..."
                className="w-full pl-9 pr-3 py-1.5 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500"
              />
            </div>
            <select
              value={typeFilter}
              onChange={(e) => setTypeFilter(e.target.value)}
              className="text-sm border border-slate-300 rounded-lg px-2.5 py-1.5 bg-white"
            >
              <option value="">All types</option>
              <option value="statement">statement</option>
              <option value="presentation">presentation</option>
              <option value="cashflow">cashflow</option>
              <option value="notes">notes</option>
            </select>
          </div>
          <div className="divide-y divide-slate-100 max-h-[520px] overflow-y-auto">
            {docs.map((d: any) => (
              <button
                key={d.document_id}
                onClick={() => setSelectedDocId(d.document_id)}
                className={`w-full text-left py-2.5 px-2 rounded-lg transition flex items-start gap-2.5 ${
                  selectedDocId === d.document_id ? 'bg-teal-50' : 'hover:bg-slate-50'
                }`}
              >
                <FileText className="w-4 h-4 text-slate-400 mt-0.5 shrink-0" />
                <div className="min-w-0">
                  <div className="text-sm font-medium text-slate-900 truncate">{d.document_id}</div>
                  <div className="text-xs text-slate-500">
                    {d.company_name} · {d.document_type} · {d.reporting_period}
                  </div>
                </div>
              </button>
            ))}
          </div>
        </div>

        <div className="lg:col-span-7 card p-5">
          {docDetail ? (
            <div className="space-y-4">
              <div className="flex flex-wrap items-start justify-between gap-2 border-b border-slate-100 pb-3">
                <div>
                  <h2 className="text-lg font-semibold text-slate-900">{docDetail.title}</h2>
                  <p className="text-xs text-slate-500">
                    {docDetail.company_name} ({docDetail.company_id}) · {docDetail.reporting_period} · {docDetail.currency} {docDetail.units}
                  </p>
                </div>
                <span className="badge bg-slate-100 text-slate-700">{docDetail.document_type}</span>
              </div>
              <pre className="whitespace-pre-wrap text-sm bg-slate-50 border border-slate-200 rounded-lg p-4 font-mono leading-relaxed text-slate-800">
                {docDetail.content}
              </pre>
              <div className="text-xs text-slate-500 space-y-1">
                <div><strong>Source File:</strong> {docDetail.source_filename}</div>
                <div><strong>Sections:</strong> {docDetail.sections?.map((s: any) => s.section).join(', ')}</div>
                <div><strong>Chunks Indexed:</strong> {docDetail.chunks?.length || 0}</div>
                <div className="font-mono truncate"><strong>Hash:</strong> {docDetail.content_hash}</div>
              </div>
            </div>
          ) : (
            <div className="h-64 flex items-center justify-center text-sm text-slate-400">
              Select a financial document on the left to preview its content and metadata.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
