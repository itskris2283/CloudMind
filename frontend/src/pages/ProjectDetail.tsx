import { useState, useRef } from 'react'
import { useParams, Link, useNavigate } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Upload, GitBranch, Shield, MessageSquare, FileText, BookOpen, ArrowLeft, Trash2 } from 'lucide-react'
import { projectApi, analyticsApi } from '../services/api'

export default function ProjectDetail() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const fileInputRef = useRef<HTMLInputElement>(null)
  const queryClient = useQueryClient()

  const { data: projectData, isLoading } = useQuery({
    queryKey: ['project', id],
    queryFn: () => projectApi.get(id!),
    enabled: !!id,
  })

  const { data: overviewData } = useQuery({
    queryKey: ['analytics', 'overview', id],
    queryFn: () => analyticsApi.getOverview(id!),
    enabled: !!id,
  })

  const uploadMutation = useMutation({
    mutationFn: (files: File[]) => projectApi.upload(id!, files),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['project', id] })
      queryClient.invalidateQueries({ queryKey: ['analytics', 'overview', id] })
    },
  })

  const deleteMutation = useMutation({
    mutationFn: () => projectApi.delete(id!),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['projects'] })
      navigate('/projects')
    },
  })

  const project = projectData?.data?.data
  const overview = overviewData?.data?.data

  if (isLoading) return <div className="text-center py-12 text-gray-400">Loading...</div>
  if (!project) return <div className="text-center py-12 text-gray-400">Project not found</div>

  const handleUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files
    if (files) {
      uploadMutation.mutate(Array.from(files))
    }
  }

  const dna = overview?.dna

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-4">
          <Link to="/projects" className="text-gray-400 hover:text-white">
            <ArrowLeft className="w-5 h-5" />
          </Link>
          <div>
            <h1 className="text-2xl font-bold text-white">{project.name}</h1>
            <p className="text-sm text-gray-400 capitalize">{project.project_type}</p>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <input
            ref={fileInputRef}
            type="file"
            multiple
            className="hidden"
            onChange={handleUpload}
          />
          <button
            onClick={() => fileInputRef.current?.click()}
            className="btn-primary flex items-center gap-2"
          >
            <Upload className="w-4 h-4" />
            Upload Files
          </button>
          <button
            onClick={() => deleteMutation.mutate()}
            className="btn-ghost text-red-400 hover:text-red-300"
          >
            <Trash2 className="w-4 h-4" />
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatBox label="Resources" value={overview?.resource_count || 0} />
        <StatBox label="Relationships" value={overview?.relationship_count || 0} />
        <StatBox label="DNA Score" value={dna?.overall ? `${dna.overall}/100` : '--'} />
        <StatBox label="Security" value={overview?.security?.score ? `${overview.security.score}/100` : '--'} />
      </div>

      {dna && (
        <div className="card">
          <h3 className="text-lg font-semibold text-white mb-4">Infrastructure DNA</h3>
          <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-4">
            {Object.entries({
              Security: dna.security,
              Scalability: dna.scalability,
              Availability: dna.availability,
              'Cost Efficiency': dna.cost_efficiency,
              Maintainability: dna.maintainability,
              Documentation: dna.documentation,
              Monitoring: dna.monitoring,
              Automation: dna.automation,
              'Disaster Recovery': dna.disaster_recovery,
              Performance: dna.performance,
            }).map(([label, score]) => (
              <div key={label} className="text-center">
                <div className="text-2xl font-bold text-white mb-1">{score}</div>
                <div className="text-xs text-gray-400">{label}</div>
              </div>
            ))}
          </div>
          <div className="mt-4 pt-4 border-t border-dark-700 text-center">
            <span className={`text-sm font-medium ${
              dna.level === 'Production Ready' || dna.level === 'Excellent' || dna.level === 'Elite'
                ? 'text-green-400' : dna.level === 'Needs Improvement' ? 'text-yellow-400' : 'text-red-400'
            }`}>
              {dna.level}
            </span>
          </div>
        </div>
      )}

      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-4">
        <ActionCard to={`/projects/${id}/explorer`} icon={GitBranch} label="Explorer" />
        <ActionCard to={`/projects/${id}/graph`} icon={GitBranch} label="Knowledge Graph" />
        <ActionCard to={`/projects/${id}/chat`} icon={MessageSquare} label="AI Chat" />
        <ActionCard to={`/projects/${id}/security`} icon={Shield} label="Security" />
        <ActionCard to={`/projects/${id}/reports`} icon={FileText} label="Reports" />
        <ActionCard to={`/projects/${id}/documentation`} icon={BookOpen} label="Documentation" />
      </div>

      {uploadMutation.isPending && (
        <div className="card text-center text-accent">
          <p>Processing upload...</p>
        </div>
      )}
    </div>
  )
}

function StatBox({ label, value }: { label: string; value: number | string }) {
  return (
    <div className="card text-center">
      <div className="text-2xl font-bold text-white">{value}</div>
      <div className="text-sm text-gray-400">{label}</div>
    </div>
  )
}

function ActionCard({ to, icon: Icon, label }: { to: string; icon: any; label: string }) {
  return (
    <Link to={to} className="card flex flex-col items-center gap-3 hover:bg-dark-700 transition-colors">
      <div className="w-12 h-12 rounded-xl bg-accent/10 flex items-center justify-center">
        <Icon className="w-6 h-6 text-accent" />
      </div>
      <span className="text-sm font-medium text-white">{label}</span>
    </Link>
  )
}
