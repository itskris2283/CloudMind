import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { FolderKanban, Shield, GitBranch, MessageSquare, FileText, TrendingUp } from 'lucide-react'
import { projectApi } from '../services/api'

export default function Dashboard() {
  const { data: projectsData } = useQuery({
    queryKey: ['projects'],
    queryFn: () => projectApi.list({ page_size: 5 }),
  })

  const projects = projectsData?.data?.data || []

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          icon={FolderKanban}
          label="Total Projects"
          value={projectsData?.data?.total || 0}
          color="accent"
        />
        <StatCard
          icon={Shield}
          label="Security Score"
          value="--"
          color="green"
        />
        <StatCard
          icon={GitBranch}
          label="Resources Analyzed"
          value={projects.reduce((acc: number, p: any) => acc + (p.resource_count || 0), 0)}
          color="blue"
        />
        <StatCard
          icon={TrendingUp}
          label="Infrastructure DNA"
          value="--"
          color="purple"
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="card">
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-lg font-semibold text-white">Recent Projects</h3>
            <Link to="/projects" className="text-sm text-accent hover:text-accent-300">
              View all
            </Link>
          </div>
          {projects.length === 0 ? (
            <div className="text-center py-12">
              <FolderKanban className="w-12 h-12 text-gray-600 mx-auto mb-3" />
              <p className="text-gray-400">No projects yet</p>
              <Link to="/projects" className="btn-primary inline-block mt-4">
                Create Project
              </Link>
            </div>
          ) : (
            <div className="space-y-3">
              {projects.map((project: any) => (
                <Link
                  key={project.id}
                  to={`/projects/${project.id}`}
                  className="flex items-center justify-between p-3 rounded-lg bg-dark-800 hover:bg-dark-700 transition-colors"
                >
                  <div>
                    <p className="text-white font-medium">{project.name}</p>
                    <p className="text-sm text-gray-400">{project.project_type} · {project.resource_count} resources</p>
                  </div>
                  <span className={`badge ${
                    project.status === 'ready' ? 'badge-low' : 'badge-medium'
                  }`}>
                    {project.status}
                  </span>
                </Link>
              ))}
            </div>
          )}
        </div>

        <div className="card">
          <div className="flex items-center gap-3 mb-4">
            <MessageSquare className="w-5 h-5 text-accent" />
            <h3 className="text-lg font-semibold text-white">Quick Actions</h3>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <QuickAction to="/projects" icon={FolderKanban} label="Browse Projects" />
            <QuickAction to="/settings" icon={FileText} label="Settings" />
          </div>
        </div>
      </div>
    </div>
  )
}

const colorMap: Record<string, string> = {
  accent: 'bg-accent/10 text-accent',
  green: 'bg-green-500/10 text-green-400',
  blue: 'bg-blue-500/10 text-blue-400',
  purple: 'bg-purple-500/10 text-purple-400',
}

function StatCard({ icon: Icon, label, value, color }: {
  icon: any; label: string; value: number | string; color: string
}) {
  const colors = colorMap[color] || colorMap.accent
  const [bgClass, textClass] = colors.split(' ')
  return (
    <div className="card">
      <div className="flex items-center justify-between mb-3">
        <div className={`w-10 h-10 rounded-lg ${bgClass} flex items-center justify-center`}>
          <Icon className={`w-5 h-5 ${textClass}`} />
        </div>
      </div>
      <p className="text-2xl font-bold text-white">{value}</p>
      <p className="text-sm text-gray-400 mt-1">{label}</p>
    </div>
  )
}

function QuickAction({ to, icon: Icon, label }: { to: string; icon: any; label: string }) {
  return (
    <Link
      to={to}
      className="flex flex-col items-center gap-2 p-4 rounded-lg bg-dark-800 hover:bg-dark-700 transition-colors text-center"
    >
      <Icon className="w-6 h-6 text-accent" />
      <span className="text-sm text-gray-300">{label}</span>
    </Link>
  )
}
