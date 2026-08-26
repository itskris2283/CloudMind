import { useState } from 'react'
import { useParams } from 'react-router-dom'
import { useMutation } from '@tanstack/react-query'
import { FileText, Download } from 'lucide-react'
import { analyticsApi } from '../services/api'
import ReactMarkdown from 'react-markdown'

const reportTypes = [
  { value: 'summary', label: 'Infrastructure Summary' },
  { value: 'dna', label: 'DNA Report' },
  { value: 'security', label: 'Security Report' },
]

export default function Reports() {
  const { id } = useParams<{ id: string }>()
  const [selectedType, setSelectedType] = useState('summary')

  const reportMutation = useMutation({
    mutationFn: (type: string) => analyticsApi.getReport(id!, type),
  })

  const generate = () => {
    reportMutation.mutate(selectedType)
  }

  const reportContent = reportMutation.data?.data?.data?.content

  const downloadMarkdown = () => {
    if (!reportContent) return
    const blob = new Blob([reportContent], { type: 'text/markdown' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${selectedType}-report.md`
    a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold text-white">Reports</h1>

      <div className="flex items-center gap-4">
        <select
          className="input w-auto"
          value={selectedType}
          onChange={(e) => setSelectedType(e.target.value)}
        >
          {reportTypes.map((t) => (
            <option key={t.value} value={t.value}>{t.label}</option>
          ))}
        </select>
        <button
          onClick={generate}
          className="btn-primary flex items-center gap-2"
          disabled={reportMutation.isPending}
        >
          <FileText className="w-4 h-4" />
          Generate Report
        </button>
        {reportContent && (
          <button onClick={downloadMarkdown} className="btn-ghost flex items-center gap-2">
            <Download className="w-4 h-4" />
            Download
          </button>
        )}
      </div>

      {reportMutation.isPending && (
        <div className="text-center py-8 text-gray-400">Generating report...</div>
      )}

      {reportContent && (
        <div className="card">
          <div className="prose prose-invert prose-sm max-w-none">
            <ReactMarkdown>{reportContent}</ReactMarkdown>
          </div>
        </div>
      )}
    </div>
  )
}
