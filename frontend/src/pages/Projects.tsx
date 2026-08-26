import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Link, useNavigate } from 'react-router-dom'
import { Plus, Trash2, FolderKanban, Braces, Box, FileJson, Container } from 'lucide-react'
import { projectApi } from '../services/api'

const typeIcons: Record<string, any> = {
  terraform: Braces,
  kubernetes: Box,
  docker_compose: Container,
  docker: Container,
  cloudformation: FileJson,
}

export default function Projects() {
  const [showCreate, setShowCreate] = useState(false)
  const [projectName, setProjectName] = useState('')
  const [projectDesc, setProjectDesc] = useState('')
  const queryClient = useQueryClient()
  const navigate = useNavigate()

  const { data, isLoading } = useQuery({
    queryKey: ['projects'],
    queryFn: () => projectApi.list(),
  })

  const createMutation = useMutation({
    mutationFn: (data: { name: string; description: string }) =>
      projectApi.create(data),
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ['projects'] })
      setShowCreate(false)
      setProjectName('')
      setProjectDesc('')
      navigate(`/projects/${res.data.data.id}`)
    },
  })

  const deleteMutation = useMutation({
    mutationFn: (id: string) => projectApi.delete(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['projects'] }),
  })

  const projects = data?.data?.data || []

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold text-white">Projects</h1>
        <button onClick={() => setShowCreate(true)} className="btn-primary flex items-center gap-2">
          <Plus className="w-4 h-4" />
          New Project
        </button>
      </div>

      {showCreate && (
        <div className="card max-w-lg">
          <h3 className="text-lg font-semibold text-white mb-4">Create New Project</h3>
          <div className="space-y-3">
            <input
              className="input"
              placeholder="Project name"
              value={projectName}
              onChange={(e) => setProjectName(e.target.value)}
            />
            <textarea
              className="input min-h-[80px]"
              placeholder="Description (optional)"
              value={projectDesc}
              onChange={(e) => setProjectDesc(e.target.value)}
            />
            <div className="flex gap-2">
              <button
                onClick={() => createMutation.mutate({ name: projectName, description: projectDesc })}
                className="btn-primary"
                disabled={!projectName || createMutation.isPending}
              >
                Create
              </button>
              <button onClick={() => setShowCreate(false)} className="btn-ghost">
                Cancel
              </button>
            </div>
          </div>
        </div>
      )}

      {isLoading ? (
        <div className="text-center py-12 text-gray-400">Loading...</div>
      ) : projects.length === 0 ? (
        <div className="text-center py-16">
          <FolderKanban className="w-16 h-16 text-gray-600 mx-auto mb-4" />
          <h3 className="text-xl text-white font-medium mb-2">No projects yet</h3>
          <p className="text-gray-400 mb-6">Create your first project to start analyzing infrastructure</p>
          <button onClick={() => setShowCreate(true)} className="btn-primary">
            Create Project
          </button>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {projects.map((project: any) => {
            const Icon = typeIcons[project.project_type] || FolderKanban
            return (
              <div key={project.id} className="card group">
                <div className="flex items-start justify-between mb-3">
                  <div className="flex items-center gap-3">
                    <div className="w-10 h-10 rounded-lg bg-accent/10 flex items-center justify-center">
                      <Icon className="w-5 h-5 text-accent" />
                    </div>
                    <div>
                      <Link to={`/projects/${project.id}`} className="text-white font-medium hover:text-accent">
                        {project.name}
                      </Link>
                      <p className="text-xs text-gray-500 capitalize">{project.project_type}</p>
                    </div>
                  </div>
                  <button
                    onClick={() => deleteMutation.mutate(project.id)}
                    className="opacity-0 group-hover:opacity-100 p-1 hover:bg-dark-700 rounded transition-all"
                  >
                    <Trash2 className="w-4 h-4 text-gray-500 hover:text-red-400" />
                  </button>
                </div>
                <div className="flex items-center gap-4 text-sm text-gray-400">
                  <span>{project.resource_count || 0} resources</span>
                  <span className={`badge ${
                    project.status === 'ready' ? 'badge-low' : 'badge-medium'
                  }`}>{project.status}</span>
                </div>
                {project.summary && (
                  <p className="text-sm text-gray-500 mt-2 line-clamp-2">{project.summary}</p>
                )}
                <div className="flex gap-2 mt-4 pt-3 border-t border-dark-700">
                  <Link to={`/projects/${project.id}/explorer`} className="btn-ghost text-xs py-1.5">
                    Explore
                  </Link>
                  <Link to={`/projects/${project.id}/graph`} className="btn-ghost text-xs py-1.5">
                    Graph
                  </Link>
                  <Link to={`/projects/${project.id}/chat`} className="btn-ghost text-xs py-1.5">
                    Chat
                  </Link>
                  <Link to={`/projects/${project.id}/security`} className="btn-ghost text-xs py-1.5">
                    Security
                  </Link>
                </div>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
