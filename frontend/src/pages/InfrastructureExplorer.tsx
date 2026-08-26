import { useState } from 'react'
import { useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { resourceApi } from '../services/api'

export default function InfrastructureExplorer() {
  const { id } = useParams<{ id: string }>()
  const [selectedType, setSelectedType] = useState<string>('')

  const { data: typesData } = useQuery({
    queryKey: ['resource-types', id],
    queryFn: () => resourceApi.getTypes(id!),
    enabled: !!id,
  })

  const { data: resourcesData } = useQuery({
    queryKey: ['resources', id, selectedType],
    queryFn: () => resourceApi.list(id!, { type: selectedType || undefined }),
    enabled: !!id,
  })

  const types = typesData?.data?.data || []
  const resources = resourcesData?.data?.data || []

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold text-white">Infrastructure Explorer</h1>

      <div className="flex gap-2 flex-wrap">
        <button
          onClick={() => setSelectedType('')}
          className={`px-3 py-1.5 rounded-lg text-sm transition-colors ${
            !selectedType ? 'bg-accent text-white' : 'bg-dark-800 text-gray-400 hover:text-white'
          }`}
        >
          All ({types.reduce((s: number, t: any) => s + t.count, 0)})
        </button>
        {types.map((t: any) => (
          <button
            key={t.type}
            onClick={() => setSelectedType(t.type)}
            className={`px-3 py-1.5 rounded-lg text-sm transition-colors ${
              selectedType === t.type ? 'bg-accent text-white' : 'bg-dark-800 text-gray-400 hover:text-white'
            }`}
          >
            {t.type} ({t.count})
          </button>
        ))}
      </div>

      <div className="space-y-3">
        {resources.map((resource: any) => (
          <ResourceCard key={resource.id} resource={resource} />
        ))}
      </div>
    </div>
  )
}

function ResourceCard({ resource }: { resource: any }) {
  const [expanded, setExpanded] = useState(false)

  const properties = resource.properties || {}

  return (
    <div className="card">
      <div className="flex items-start justify-between cursor-pointer" onClick={() => setExpanded(!expanded)}>
        <div>
          <h3 className="text-white font-medium">{resource.name}</h3>
          <p className="text-sm text-gray-400">{resource.type}</p>
        </div>
        {resource.provider && (
          <span className="badge bg-accent/10 text-accent text-xs">{resource.provider}</span>
        )}
      </div>
      {expanded && (
        <div className="mt-4 pt-4 border-t border-dark-700 space-y-2">
          {Object.entries(properties).slice(0, 10).map(([key, value]) => (
            <div key={key} className="flex text-sm">
              <span className="text-gray-400 w-40 shrink-0">{key}</span>
              <span className="text-white truncate">{String(value)}</span>
            </div>
          ))}
          {resource.tags && Object.keys(resource.tags).length > 0 && (
            <div className="pt-2">
              <p className="text-sm text-gray-400 mb-1">Tags</p>
              <div className="flex gap-1 flex-wrap">
                {Object.entries(resource.tags).map(([k, v]) => (
                  <span key={k} className="badge bg-dark-700 text-gray-300 text-xs">
                    {k}: {String(v)}
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
