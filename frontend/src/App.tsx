import { Route, Routes } from 'react-router-dom';
import AppLayout from './layouts/AppLayout';
import OverviewPage from './pages/OverviewPage';
import DatasetExplorerPage from './pages/DatasetExplorerPage';
import TaskExplorerPage from './pages/TaskExplorerPage';
import AgentArchitecturePage from './pages/AgentArchitecturePage';
import ExperimentLauncherPage from './pages/ExperimentLauncherPage';
import LiveMonitorPage from './pages/LiveMonitorPage';
import AgentComparisonPage from './pages/AgentComparisonPage';
import EvidenceInspectorPage from './pages/EvidenceInspectorPage';
import ExperimentHistoryPage from './pages/ExperimentHistoryPage';
import ReportsPage from './pages/ReportsPage';
import SettingsPage from './pages/SettingsPage';

export default function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route path="/" element={<OverviewPage />} />
        <Route path="/dataset" element={<DatasetExplorerPage />} />
        <Route path="/tasks" element={<TaskExplorerPage />} />
        <Route path="/agents" element={<AgentArchitecturePage />} />
        <Route path="/experiments/new" element={<ExperimentLauncherPage />} />
        <Route path="/monitor" element={<LiveMonitorPage />} />
        <Route path="/compare" element={<AgentComparisonPage />} />
        <Route path="/evidence" element={<EvidenceInspectorPage />} />
        <Route path="/history" element={<ExperimentHistoryPage />} />
        <Route path="/reports" element={<ReportsPage />} />
        <Route path="/settings" element={<SettingsPage />} />
      </Route>
    </Routes>
  );
}
