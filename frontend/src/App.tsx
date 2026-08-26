import { Routes, Route, Navigate } from 'react-router-dom'
import AppLayout from './layouts/AppLayout'
import Dashboard from './pages/Dashboard'
import Projects from './pages/Projects'
import ProjectDetail from './pages/ProjectDetail'
import InfrastructureExplorer from './pages/InfrastructureExplorer'
import KnowledgeGraph from './pages/KnowledgeGraph'
import AIChat from './pages/AIChat'
import SecurityCenter from './pages/SecurityCenter'
import Reports from './pages/Reports'
import Documentation from './pages/Documentation'
import Settings from './pages/Settings'
import Login from './pages/Login'

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/" element={<AppLayout />}>
        <Route index element={<Navigate to="/dashboard" replace />} />
        <Route path="dashboard" element={<Dashboard />} />
        <Route path="projects" element={<Projects />} />
        <Route path="projects/:id" element={<ProjectDetail />} />
        <Route path="projects/:id/explorer" element={<InfrastructureExplorer />} />
        <Route path="projects/:id/graph" element={<KnowledgeGraph />} />
        <Route path="projects/:id/chat" element={<AIChat />} />
        <Route path="projects/:id/security" element={<SecurityCenter />} />
        <Route path="projects/:id/reports" element={<Reports />} />
        <Route path="projects/:id/documentation" element={<Documentation />} />
        <Route path="settings" element={<Settings />} />
      </Route>
    </Routes>
  )
}
