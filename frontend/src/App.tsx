import { Routes, Route, Link } from 'react-router-dom'
import Dashboard from './pages/Dashboard'
import ApplicationDetail from './pages/ApplicationDetail'
import NewApplication from './pages/NewApplication'
import StoriesLibrary from './pages/StoriesLibrary'
import Scheduling from './pages/Scheduling'
import Settings from './pages/Settings'
import Observability from './pages/Observability'

export default function App() {
  return (
    <div className="min-h-screen bg-gray-50 text-gray-900">
      <nav className="bg-white border-b px-6 py-3 flex gap-6 items-center">
        <Link to="/" className="font-semibold text-lg">
          Job Tracker
        </Link>
        <Link to="/new" className="text-blue-600 hover:underline">
          + New Application
        </Link>
        <Link to="/stories" className="text-blue-600 hover:underline">
          Stories
        </Link>
        <Link to="/scheduling" className="text-blue-600 hover:underline">
          Scheduling
        </Link>
        <Link to="/observability" className="text-blue-600 hover:underline">
          Observability
        </Link>
        <Link to="/settings" className="text-blue-600 hover:underline">
          Settings
        </Link>
      </nav>
      <main className="max-w-5xl mx-auto p-6">
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/new" element={<NewApplication />} />
          <Route path="/stories" element={<StoriesLibrary />} />
          <Route path="/scheduling" element={<Scheduling />} />
          <Route path="/observability" element={<Observability />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="/applications/:id" element={<ApplicationDetail />} />
        </Routes>
      </main>
    </div>
  )
}
