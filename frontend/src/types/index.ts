export interface Project {
  id: string
  name: string
  description?: string
  project_type: string
  status: string
  resource_count: number
  file_count: number
  architecture_type?: string
  complexity_score?: number
  summary?: string
  created_at: string
  updated_at: string
}

export interface Resource {
  id: string
  project_id: string
  type: string
  name: string
  provider?: string
  file?: string
  line?: number
  properties: Record<string, any>
  module?: string
  region?: string
  tags: Record<string, string>
  purpose?: string
  role?: string
  criticality?: string
  description?: string
}

export interface Relationship {
  id: string
  project_id: string
  source: string
  target: string
  relationship: string
  confidence: number
  evidence?: string
}

export interface GraphNode {
  id: string
  type: string
  name?: string
  provider?: string
  module?: string
  region?: string
}

export interface GraphEdge {
  source: string
  target: string
  relationship: string
  confidence: number
}

export interface GraphData {
  nodes: GraphNode[]
  edges: GraphEdge[]
  summary?: {
    nodes: number
    edges: number
    density: number
    resource_types: Record<string, number>
    relationship_types: Record<string, number>
  }
}

export interface DNAProfile {
  security: number
  scalability: number
  availability: number
  reliability: number
  networking: number
  performance: number
  automation: number
  maintainability: number
  documentation: number
  monitoring: number
  cost_efficiency: number
  disaster_recovery: number
  operational_readiness: number
  overall: number
  level: string
}

export interface SecurityAnalysis {
  score: number
  risks: Risk[]
  summary: string
  dangerous_policies?: number
  hardcoded_secrets?: number
  missing_backups?: number
  open_ports?: number
  public_resources?: number
  weak_security_groups?: number
  unencrypted_storage?: number
}

export interface Risk {
  severity: string
  category: string
  title: string
  description: string
  recommendation: string
  confidence: number
  affected_resources: string[]
}

export interface ChatMessage {
  id: string
  session_id: string
  role: string
  content: string
  created_at: string
}

export interface ChatSession {
  id: string
  project_id: string
  title: string
  message_count: number
  created_at: string
  updated_at: string
}

export interface Report {
  id: string
  project_id: string
  type: string
  title: string
  content: string
  version: number
}

export interface APIResponse<T = any> {
  success: boolean
  data: T
  message?: string
}

export interface PaginatedResponse<T = any> {
  success: boolean
  data: T[]
  total: number
  page: number
  page_size: number
  total_pages: number
}
