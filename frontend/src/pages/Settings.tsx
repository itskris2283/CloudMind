import { useState } from 'react'
import { Palette, Bot, Cloud } from 'lucide-react'

export default function Settings() {
  const [theme, setTheme] = useState(() => localStorage.getItem('theme') || 'dark')

  const handleThemeChange = (t: string) => {
    setTheme(t)
    localStorage.setItem('theme', t)
    document.documentElement.classList.toggle('dark', t === 'dark')
  }

  return (
    <div className="space-y-6 max-w-2xl">
      <h1 className="text-2xl font-bold text-white">Settings</h1>

      <div className="card space-y-6">
        <div className="flex items-center gap-3 pb-4 border-b border-dark-700">
          <Palette className="w-5 h-5 text-accent" />
          <h3 className="text-lg font-medium text-white">Appearance</h3>
        </div>
        <div className="flex items-center justify-between">
          <span className="text-gray-300">Theme</span>
          <select
            className="input w-auto"
            value={theme}
            onChange={(e) => handleThemeChange(e.target.value)}
          >
            <option value="dark">Dark</option>
            <option value="light">Light</option>
          </select>
        </div>
      </div>

      <div className="card space-y-6">
        <div className="flex items-center gap-3 pb-4 border-b border-dark-700">
          <Bot className="w-5 h-5 text-accent" />
          <h3 className="text-lg font-medium text-white">AI Model</h3>
        </div>
        <div className="flex items-center justify-between">
          <div>
            <span className="text-gray-300">Default Model</span>
            <p className="text-sm text-gray-500">Model used for AI chat and analysis</p>
          </div>
          <select
            className="input w-auto"
            value={localStorage.getItem('ai_model') || 'openrouter/free'}
            onChange={(e) => localStorage.setItem('ai_model', e.target.value)}
          >
            <option value="openrouter/free">Auto (Free)</option>
            <option value="google/gemma-4-26b-a4b-it:free">Gemma 4 26B</option>
            <option value="nvidia/nemotron-3-nano-30b-a3b:free">Nemotron Nano</option>
            <option value="openai/gpt-4o-mini">GPT-4o Mini</option>
            <option value="anthropic/claude-3.5-sonnet">Claude 3.5 Sonnet</option>
          </select>
        </div>
      </div>

      <div className="card space-y-6">
        <div className="flex items-center gap-3 pb-4 border-b border-dark-700">
          <Cloud className="w-5 h-5 text-accent" />
          <h3 className="text-lg font-medium text-white">Workspace</h3>
        </div>
        <div className="text-sm text-gray-400">
          <p>CloudMind v1.0.0</p>
          <p className="mt-1">AI Operating System for Cloud Infrastructure</p>
        </div>
      </div>
    </div>
  )
}
