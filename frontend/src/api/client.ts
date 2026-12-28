const BASE = '/api/v1';

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) },
    ...init,
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body.detail || JSON.stringify(body);
    } catch {
      // ignore
    }
    throw new Error(`${res.status}: ${detail}`);
  }
  return res.json();
}

export const api = {
  // System
  getHealth: () => req<{ status: string; version: string }>('/health'),
  getSystemStatus: () => req<any>('/system/status'),
  getModels: () => req<{ ollama_connected: boolean; models: string[]; default_model: string }>('/system/models'),

  // Datasets
  listDatasets: () => req<any[]>('/datasets'),
  getDataset: (id: string) => req<any>(`/datasets/${id}`),
  ingestDataset: (body: any) => req<any>('/datasets/ingest', { method: 'POST', body: JSON.stringify(body) }),
  validateDataset: (id: string) => req<any>(`/datasets/${id}/validate`, { method: 'POST' }),
  listCompanies: (id: string) => req<any[]>(`/datasets/${id}/companies`),
  listDocuments: (id: string, params?: { company_id?: string; document_type?: string; q?: string }) => {
    const sp = new URLSearchParams();
    if (params?.company_id) sp.set('company_id', params.company_id);
    if (params?.document_type) sp.set('document_type', params.document_type);
    if (params?.q) sp.set('q', params.q);
    const qs = sp.toString();
    return req<any[]>(`/datasets/${id}/documents${qs ? `?${qs}` : ''}`);
  },
  getDocument: (docId: string, datasetId = 'pilot_v1') => req<any>(`/documents/${docId}?dataset_id=${datasetId}`),
  listTasks: (id: string, params?: { company_id?: string; category?: string; split?: string }) => {
    const sp = new URLSearchParams();
    if (params?.company_id) sp.set('company_id', params.company_id);
    if (params?.category) sp.set('category', params.category);
    if (params?.split && params.split !== 'all') sp.set('split', params.split);
    const qs = sp.toString();
    return req<any[]>(`/datasets/${id}/tasks${qs ? `?${qs}` : ''}`);
  },
  getEvaluatorGroundTruth: (datasetId: string, taskId: string) =>
    req<any>(`/evaluator/datasets/${datasetId}/tasks/${taskId}/ground_truth`),

  // Agents
  listAgents: () => req<any[]>('/agents'),
  executeAgent: (agentId: string, body: any) =>
    req<any>(`/agents/${agentId}/execute`, { method: 'POST', body: JSON.stringify(body) }),

  // Experiments
  listExperiments: () => req<any[]>('/experiments'),
  getExperiment: (id: string) => req<any>(`/experiments/${id}`),
  createExperiment: (body: any) => req<any>('/experiments', { method: 'POST', body: JSON.stringify(body) }),
  startExperiment: (id: string) => req<any>(`/experiments/${id}/start`, { method: 'POST' }),
  cancelExperiment: (id: string) => req<any>(`/experiments/${id}/cancel`, { method: 'POST' }),
  getExperimentResults: (id: string) => req<any[]>(`/experiments/${id}/results`),
  getExperimentMetrics: (id: string) => req<any>(`/experiments/${id}/metrics`),

  // Reports
  listReports: () => req<any[]>('/reports'),
  generateReport: (body: any) => req<any>('/reports/generate', { method: 'POST', body: JSON.stringify(body) }),
  getReport: (id: string) => req<any>(`/reports/${id}`),
};

export function fmtMetric(v: number | null | undefined, digits = 3): string {
  if (v === null || v === undefined || Number.isNaN(v)) return 'N/A';
  return v.toFixed(digits);
}

export function fmtPct(v: number | null | undefined): string {
  if (v === null || v === undefined || Number.isNaN(v)) return 'N/A';
  return `${(v * 100).toFixed(1)}%`;
}
