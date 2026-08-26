import { useLocation } from 'react-router-dom'

const pageTitles: Record<string, string> = {
  '/dashboard': 'Dashboard',
  '/projects': 'Projects',
  '/settings': 'Settings',
}

export default function TopBar() {
  const location = useLocation()
  const basePath = '/' + location.pathname.split('/')[1]
  const title = pageTitles[basePath] || 'CloudMind'

  return (
    <header className="h-14 border-b border-dark-700 flex items-center justify-between px-6 bg-dark-950/50 backdrop-blur-xl">
      <h2 className="text-lg font-semibold text-white">{title}</h2>
      <div className="flex items-center gap-3">
        <div className="w-8 h-8 rounded-full bg-accent/20 flex items-center justify-center text-sm text-accent font-medium">
          U
        </div>
      </div>
    </header>
  )
}
