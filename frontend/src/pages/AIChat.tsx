import { useState, useRef, useEffect } from 'react'
import { useParams } from 'react-router-dom'
import { useQuery, useMutation } from '@tanstack/react-query'
import { Send, MessageSquare } from 'lucide-react'
import { chatApi } from '../services/api'
import ReactMarkdown from 'react-markdown'

export default function AIChat() {
  const { id } = useParams<{ id: string }>()
  const [message, setMessage] = useState('')
  const [sessionId, setSessionId] = useState<string | null>(null)
  const [messages, setMessages] = useState<{ role: string; content: string }[]>([])
  const messagesEndRef = useRef<HTMLDivElement>(null)

  const { data: sessionsData } = useQuery({
    queryKey: ['sessions', id],
    queryFn: () => chatApi.listSessions(id!),
    enabled: !!id,
  })

  const { data: sessionMessages } = useQuery({
    queryKey: ['messages', sessionId],
    queryFn: () => chatApi.getMessages(sessionId!),
    enabled: !!sessionId,
  })

  useEffect(() => {
    if (sessionMessages?.data?.data) {
      setMessages(
        sessionMessages.data.data.map((m: any) => ({
          role: m.role,
          content: m.content,
        }))
      )
    }
  }, [sessionMessages])

  const chatMutation = useMutation({
    mutationFn: (msg: string) =>
      chatApi.send({
        project_id: id,
        message: msg,
        session_id: sessionId,
      }),
    onSuccess: (res) => {
      const data = res.data.data
      if (!sessionId && data.session_id) {
        setSessionId(data.session_id)
      }
      setMessages((prev) => [
        ...prev,
        { role: 'assistant', content: data.message },
      ])
    },
  })

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  const handleSend = () => {
    if (!message.trim()) return
    setMessages((prev) => [...prev, { role: 'user', content: message }])
    chatMutation.mutate(message)
    setMessage('')
  }

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSend()
    }
  }

  const sessions = sessionsData?.data?.data || []

  return (
    <div className="flex h-[calc(100vh-8rem)] gap-4">
      <div className="flex-1 flex flex-col">
        <div className="flex-1 overflow-y-auto space-y-4 mb-4">
          {messages.length === 0 ? (
            <div className="text-center py-16">
              <MessageSquare className="w-12 h-12 text-gray-600 mx-auto mb-4" />
              <h3 className="text-lg text-white font-medium mb-2">AI Infrastructure Chat</h3>
              <p className="text-gray-400 text-sm max-w-md mx-auto">
                Ask anything about your infrastructure. For example:
              </p>
              <div className="mt-4 space-y-2 text-sm text-gray-500">
                <p>"Explain this architecture"</p>
                <p>"Find security vulnerabilities"</p>
                <p>"Generate documentation"</p>
                <p>"Can this handle 1 million users?"</p>
              </div>
            </div>
          ) : (
            messages.map((msg, i) => (
              <div key={i} className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                <div className={`max-w-[80%] rounded-xl p-4 ${
                  msg.role === 'user'
                    ? 'bg-accent/10 text-white'
                    : 'bg-dark-800 text-gray-200'
                }`}>
                  {msg.role === 'assistant' ? (
                    <ReactMarkdown className="prose prose-invert prose-sm max-w-none">
                      {msg.content}
                    </ReactMarkdown>
                  ) : (
                    <p className="text-sm">{msg.content}</p>
                  )}
                </div>
              </div>
            ))
          )}
          <div ref={messagesEndRef} />
        </div>

        <div className="flex gap-3">
          <textarea
            className="input flex-1 min-h-[48px] max-h-[120px] resize-none"
            placeholder="Ask about your infrastructure..."
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            onKeyDown={handleKeyDown}
            rows={1}
          />
          <button
            onClick={handleSend}
            className="btn-primary px-4"
            disabled={!message.trim() || chatMutation.isPending}
          >
            <Send className="w-4 h-4" />
          </button>
        </div>
      </div>

      <div className="w-64 space-y-2">
        <h3 className="text-sm font-medium text-gray-400 mb-3">Conversations</h3>
        {sessions.map((s: any) => (
          <button
            key={s.id}
            onClick={() => setSessionId(s.id)}
            className={`w-full text-left p-2 rounded-lg text-sm transition-colors ${
              sessionId === s.id ? 'bg-accent/10 text-accent' : 'text-gray-400 hover:text-white hover:bg-dark-800'
            }`}
          >
            <p className="truncate">{s.title}</p>
            <p className="text-xs text-gray-600">{s.message_count} messages</p>
          </button>
        ))}
      </div>
    </div>
  )
}
