import { useState } from 'react'
import { useParams } from 'react-router-dom'
import { useMutation } from '@tanstack/react-query'
import { BookOpen, Download } from 'lucide-react'
import { docApi } from '../services/api'
import ReactMarkdown from 'react-markdown'

export default function Documentation() {
  const { id } = useParams<{ id: string }>()
  const [docType, setDocType] = useState('full')

  const generateMutation = useMutation({
    mutationFn: () => docApi.generate(id!, docType),
  })

  const content = generateMutation.data?.data?.data?.content || ''

  const downloadMarkdown = () => {
    if (!content) return
    const blob = new Blob([content], { type: 'text/markdown' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = 'infrastructure-documentation.md'
    a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold text-white">Documentation</h1>
      </div>

      <div className="flex items-center gap-4">
        <select
          className="input w-auto"
          value={docType}
          onChange={(e) => setDocType(e.target.value)}
        >
          <option value="full">Full Documentation</option>
          <option value="overview">Overview Only</option>
          <option value="architecture">Architecture</option>
          <option value="resources">Resources</option>
          <option value="security">Security</option>
          <option value="dependencies">Dependencies</option>
        </select>
        <button
          onClick={() => generateMutation.mutate()}
          className="btn-primary flex items-center gap-2"
          disabled={generateMutation.isPending}
        >
          <BookOpen className="w-4 h-4" />
          Generate
        </button>
        {content && (
          <button onClick={downloadMarkdown} className="btn-ghost flex items-center gap-2">
            <Download className="w-4 h-4" />
            Download
          </button>
        )}
      </div>

      {generateMutation.isPending && (
        <div className="text-center py-8 text-gray-400">Generating documentation...</div>
      )}

      {content && (
        <div className="card">
          <div className="prose prose-invert prose-sm max-w-none">
            <ReactMarkdown>{content}</ReactMarkdown>
          </div>
        </div>
      )}
    </div>
  )
}
