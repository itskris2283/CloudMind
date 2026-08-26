import axios from 'axios'

const api = axios.create({
  baseURL: '/api',
  headers: {
    'Content-Type': 'application/json',
  },
})

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('token')
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      localStorage.removeItem('token')
      window.location.href = '/login'
    }
    return Promise.reject(error)
  }
)

export default api

export const authApi = {
  register: (data: { name: string; email: string; password: string }) =>
    api.post('/auth/register', data),
  login: (data: { email: string; password: string }) =>
    api.post('/auth/login', data),
  refresh: (data: { refresh_token: string }) =>
    api.post('/auth/refresh', data),
  me: () => api.get('/auth/me'),
}

export const projectApi = {
  list: (params?: any) => api.get('/projects', { params }),
  get: (id: string) => api.get(`/projects/${id}`),
  create: (data: any) => api.post('/projects', data),
  delete: (id: string) => api.delete(`/projects/${id}`),
  upload: (id: string, files: File[]) => {
    const formData = new FormData()
    files.forEach((f) => formData.append('files', f))
    return api.post(`/projects/${id}/upload`, formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },
}

export const resourceApi = {
  list: (projectId: string, params?: any) =>
    api.get('/resources', { params: { project_id: projectId, ...params } }),
  get: (id: string) => api.get(`/resources/${id}`),
  getTypes: (projectId: string) =>
    api.get('/resources/types', { params: { project_id: projectId } }),
  getRelationships: (id: string) => api.get(`/resources/${id}/relationships`),
}

export const graphApi = {
  get: (projectId: string) => api.get(`/graph/project/${projectId}`),
  getSummary: (projectId: string) => api.get(`/graph/project/${projectId}/summary`),
  getResourceInfo: (resourceId: string) => api.get(`/graph/resource/${resourceId}`),
  getCommunities: (projectId: string) => api.get(`/graph/communities/${projectId}`),
  getCentral: (projectId: string) => api.get(`/graph/central/${projectId}`),
  getSPOF: (projectId: string) => api.get(`/graph/spof/${projectId}`),
}

export const chatApi = {
  send: (data: any) => api.post('/chat', data),
  createSession: (data: any) => api.post('/chat/sessions', data),
  listSessions: (projectId: string) =>
    api.get('/chat/sessions', { params: { project_id: projectId } }),
  getSession: (id: string) => api.get(`/chat/sessions/${id}`),
  getMessages: (id: string) => api.get(`/chat/sessions/${id}/messages`),
  deleteSession: (id: string) => api.delete(`/chat/sessions/${id}`),
}

export const analyticsApi = {
  getDNA: (projectId: string) => api.get(`/analytics/dna/${projectId}`),
  getSecurity: (projectId: string) => api.get(`/analytics/security/${projectId}`),
  getOverview: (projectId: string) => api.get(`/analytics/overview/${projectId}`),
  getRecommendations: (projectId: string) =>
    api.get(`/analytics/recommendations/${projectId}`),
  getReport: (projectId: string, type: string) =>
    api.get(`/analytics/report/${projectId}`, { params: { report_type: type } }),
}

export const docApi = {
  generate: (projectId: string, type: string = 'full') =>
    api.post(`/documentation/generate/${projectId}`, null, { params: { doc_type: type } }),
  get: (projectId: string) => api.get(`/documentation/${projectId}`),
}
