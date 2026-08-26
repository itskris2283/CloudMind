import { useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Shield, AlertTriangle, Info } from 'lucide-react'
import { analyticsApi } from '../services/api'

export default function SecurityCenter() {
  const { id } = useParams<{ id: string }>()

  const { data: securityData, isLoading } = useQuery({
    queryKey: ['security', id],
    queryFn: () => analyticsApi.getSecurity(id!),
    enabled: !!id,
  })

  const security = securityData?.data?.data

  if (isLoading) return <div className="text-center py-12 text-gray-400">Loading...</div>

  if (!security || !security.risks) {
    return (
      <div className="text-center py-16">
        <Shield className="w-16 h-16 text-gray-600 mx-auto mb-4" />
        <h3 className="text-xl text-white font-medium mb-2">No Security Analysis</h3>
        <p className="text-gray-400">Upload infrastructure files to run security analysis.</p>
      </div>
    )
  }

  const severityColors: Record<string, string> = {
    critical: 'bg-red-500/10 text-red-400 border-red-500/20',
    high: 'bg-orange-500/10 text-orange-400 border-orange-500/20',
    medium: 'bg-yellow-500/10 text-yellow-400 border-yellow-500/20',
    low: 'bg-green-500/10 text-green-400 border-green-500/20',
    informational: 'bg-blue-500/10 text-blue-400 border-blue-500/20',
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold text-white">Security Center</h1>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <div className="card text-center">
          <div className="text-3xl font-bold text-white mb-1">{security.score}/100</div>
          <div className="text-sm text-gray-400">Security Score</div>
        </div>
        <StatBox label="Open Ports" value={security.open_ports || 0} />
        <StatBox label="Public Resources" value={security.public_resources || 0} />
        <StatBox label="Weak SGs" value={security.weak_security_groups || 0} />
      </div>

      <div className="card">
        <p className="text-gray-300">{security.summary}</p>
      </div>

      <div className="space-y-3">
        <h2 className="text-lg font-semibold text-white">Security Risks</h2>
        {(security.risks || []).map((risk: any, i: number) => (
          <div key={i} className="card">
            <div className="flex items-start gap-3">
              {risk.severity === 'critical' || risk.severity === 'high' ? (
                <AlertTriangle className="w-5 h-5 text-red-400 mt-0.5 shrink-0" />
              ) : (
                <Info className="w-5 h-5 text-yellow-400 mt-0.5 shrink-0" />
              )}
              <div className="flex-1">
                <div className="flex items-center gap-2 mb-1">
                  <span className={`px-2 py-0.5 rounded text-xs font-medium border ${
                    severityColors[risk.severity] || severityColors.informational
                  }`}>
                    {risk.severity.toUpperCase()}
                  </span>
                  <h3 className="text-white font-medium">{risk.title}</h3>
                </div>
                <p className="text-sm text-gray-400 mb-2">{risk.description}</p>
                <div className="bg-dark-800 rounded-lg p-3">
                  <p className="text-sm text-accent">
                    <strong>Recommendation:</strong> {risk.recommendation}
                  </p>
                </div>
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}

function StatBox({ label, value }: { label: string; value: number }) {
  return (
    <div className="card text-center">
      <div className="text-2xl font-bold text-white">{value}</div>
      <div className="text-sm text-gray-400">{label}</div>
    </div>
  )
}
