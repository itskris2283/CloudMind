import { useState, useEffect, useCallback } from 'react'
import { useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import ReactFlow, {
  Controls, Background, MiniMap, useNodesState, useEdgesState,
  MarkerType, Node, Edge,
} from 'reactflow'
import 'reactflow/dist/style.css'
import { graphApi } from '../services/api'

const resourceColors: Record<string, string> = {
  compute: '#6366f1',
  storage: '#22c55e',
  networking: '#f59e0b',
  security: '#ef4444',
  database: '#3b82f6',
  container: '#8b5cf6',
  serverless: '#ec4899',
  iam: '#14b8a6',
  monitoring: '#f97316',
  dns: '#06b6d4',
  default: '#6b7280',
}

function getColor(type: string): string {
  if (!type) return resourceColors.default
  const t = type.toLowerCase()
  if (t.includes('instance') || t.includes('ec2') || t.includes('autoscaling')) return resourceColors.compute
  if (t.includes('s3') || t.includes('volume') || t.includes('ebs')) return resourceColors.storage
  if (t.includes('vpc') || t.includes('subnet') || t.includes('route') || t.includes('gateway') || t.includes('lb') || t.includes('security_group')) return resourceColors.networking
  if (t.includes('rds') || t.includes('dynamo') || t.includes('elasticache') || t.includes('redis')) return resourceColors.database
  if (t.includes('ecs') || t.includes('eks') || t.includes('docker') || t.includes('kubernetes')) return resourceColors.container
  if (t.includes('lambda') || t.includes('api_gateway')) return resourceColors.serverless
  if (t.includes('iam') || t.includes('role') || t.includes('policy')) return resourceColors.iam
  if (t.includes('cloudwatch') || t.includes('log') || t.includes('alarm')) return resourceColors.monitoring
  if (t.includes('route53') || t.includes('cloudfront')) return resourceColors.dns
  return resourceColors.default
}

export default function KnowledgeGraph() {
  const { id } = useParams<{ id: string }>()
  const [nodes, setNodes, onNodesChange] = useNodesState([])
  const [edges, setEdges, onEdgesChange] = useEdgesState([])
  const [selectedNode, setSelectedNode] = useState<any>(null)

  const { data, isLoading } = useQuery({
    queryKey: ['graph', id],
    queryFn: () => graphApi.get(id!),
    enabled: !!id,
  })

  useEffect(() => {
    const graphData = data?.data?.data
    if (!graphData) return

    const flowNodes: Node[] = (graphData.nodes || []).map((n: any, i: number) => {
      const angle = (2 * Math.PI * i) / (graphData.nodes.length || 1)
      const radius = Math.min(300, Math.max(150, graphData.nodes.length * 15))
      return {
        id: n.id,
        type: 'default',
        position: {
          x: 400 + radius * Math.cos(angle),
          y: 300 + radius * Math.sin(angle),
        },
        data: {
          label: n.id.length > 20 ? n.id.substring(0, 20) + '...' : n.id,
          type: n.type,
        },
        style: {
          background: getColor(n.type),
          color: '#fff',
          border: 'none',
          borderRadius: '8px',
          padding: '8px 12px',
          fontSize: '12px',
          fontWeight: 500,
        },
      }
    })

    const flowEdges: Edge[] = (graphData.edges || []).map((e: any, i: number) => ({
      id: `e-${i}`,
      source: e.source,
      target: e.target,
      label: e.relationship,
      style: { stroke: '#4B5563', strokeWidth: 1 },
      markerEnd: { type: MarkerType.ArrowClosed, color: '#4B5563' },
      labelStyle: { fill: '#9CA3AF', fontSize: 10 },
    }))

    setNodes(flowNodes)
    setEdges(flowEdges)
  }, [data, setNodes, setEdges])

  const onNodeClick = useCallback((_: any, node: Node) => {
    setSelectedNode({
      id: node.id,
      type: node.data.type,
      label: node.data.label,
    })
  }, [])

  return (
    <div className="flex h-[calc(100vh-8rem)] gap-4">
      <div className="flex-1 card p-0 overflow-hidden">
        {isLoading ? (
          <div className="flex items-center justify-center h-full text-gray-400">Loading graph...</div>
        ) : nodes.length === 0 ? (
          <div className="flex items-center justify-center h-full text-gray-400">
            No graph data available. Upload infrastructure files first.
          </div>
        ) : (
          <ReactFlow
            nodes={nodes}
            edges={edges}
            onNodesChange={onNodesChange}
            onEdgesChange={onEdgesChange}
            onNodeClick={onNodeClick}
            fitView
          >
            <Controls />
            <Background color="#374151" gap={20} />
            <MiniMap
              nodeColor={(n) => getColor(n.data?.type)}
              maskColor="rgba(20, 20, 24, 0.8)"
              style={{ background: '#1e1e22' }}
            />
          </ReactFlow>
        )}
      </div>

      {selectedNode && (
        <div className="w-72 card h-fit">
          <h3 className="text-white font-medium mb-3">Resource Details</h3>
          <div className="space-y-2 text-sm">
            <p><span className="text-gray-400">Name:</span> <span className="text-white">{selectedNode.id}</span></p>
            <p><span className="text-gray-400">Type:</span> <span className="text-white">{selectedNode.type}</span></p>
          </div>
          <button
            onClick={() => setSelectedNode(null)}
            className="btn-ghost w-full mt-4 text-sm"
          >
            Close
          </button>
        </div>
      )}
    </div>
  )
}
