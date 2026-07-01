import { useEffect, useState, type FormEvent } from 'react'
import { api } from '../api'
import type { Story } from '../types'

function parseTags(tags: string | null): string[] {
  return (tags ?? '')
    .split(',')
    .map((t) => t.trim())
    .filter(Boolean)
}

export default function StoriesLibrary() {
  const [stories, setStories] = useState<Story[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [tagFilter, setTagFilter] = useState('')

  const load = () => {
    setLoading(true)
    setError('')
    api
      .listStories()
      .then(setStories)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false))
  }
  useEffect(() => {
    load()
  }, [])

  const allTags = Array.from(new Set(stories.flatMap((s) => parseTags(s.tags)))).sort()
  const filtered = tagFilter
    ? stories.filter((s) => parseTags(s.tags).includes(tagFilter))
    : stories

  return (
    <div>
      <h1 className="text-2xl font-bold mb-4">Stories Library</h1>

      <NewStoryForm onCreated={load} />

      {error && <p className="text-red-600 mb-3">{error}</p>}

      {allTags.length > 0 && (
        <div className="flex flex-wrap gap-2 mb-4 items-center">
          <span className="text-sm text-gray-500">Filter:</span>
          <button
            onClick={() => setTagFilter('')}
            className={`px-2 py-0.5 rounded text-xs ${
              tagFilter === '' ? 'bg-blue-600 text-white' : 'bg-gray-200 text-gray-700'
            }`}
          >
            All
          </button>
          {allTags.map((t) => (
            <button
              key={t}
              onClick={() => setTagFilter(t)}
              className={`px-2 py-0.5 rounded text-xs ${
                tagFilter === t ? 'bg-blue-600 text-white' : 'bg-gray-200 text-gray-700'
              }`}
            >
              {t}
            </button>
          ))}
        </div>
      )}

      {loading ? (
        <p className="text-gray-500">Loading…</p>
      ) : filtered.length === 0 ? (
        <p className="text-gray-500">No stories{tagFilter ? ` tagged "${tagFilter}"` : ''} yet.</p>
      ) : (
        <ul className="space-y-3">
          {filtered.map((s) => (
            <StoryRow key={s.id} story={s} onChange={load} />
          ))}
        </ul>
      )}
    </div>
  )
}

function NewStoryForm({ onCreated }: { onCreated: () => void }) {
  const [title, setTitle] = useState('')
  const [fullText, setFullText] = useState('')
  const [tags, setTags] = useState('')
  const [error, setError] = useState('')

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (!title.trim() || !fullText.trim()) {
      setError('Title and story text are required.')
      return
    }
    setError('')
    try {
      await api.createStory({
        title: title.trim(),
        full_text: fullText.trim(),
        tags: tags.trim() || null,
      })
      setTitle('')
      setFullText('')
      setTags('')
      onCreated()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to create story.')
    }
  }

  return (
    <form onSubmit={submit} className="bg-white p-6 rounded shadow mb-6 space-y-3">
      <h2 className="text-lg font-semibold">Add a story</h2>
      {error && <p className="text-red-600">{error}</p>}
      <input
        className="input"
        placeholder="Title, e.g. Led migration under deadline"
        value={title}
        onChange={(e) => setTitle(e.target.value)}
      />
      <textarea
        className="input h-28"
        placeholder="STAR-format story text"
        value={fullText}
        onChange={(e) => setFullText(e.target.value)}
      />
      <input
        className="input"
        placeholder="Tags (comma-separated): leadership, conflict, scale"
        value={tags}
        onChange={(e) => setTags(e.target.value)}
      />
      <button
        type="submit"
        className="bg-blue-600 text-white px-4 py-2 rounded hover:bg-blue-700"
      >
        Add story
      </button>
    </form>
  )
}

function StoryRow({ story, onChange }: { story: Story; onChange: () => void }) {
  const [editing, setEditing] = useState(false)
  const [title, setTitle] = useState(story.title)
  const [fullText, setFullText] = useState(story.full_text)
  const [tags, setTags] = useState(story.tags ?? '')

  const save = async () => {
    await api.updateStory(story.id, {
      title,
      full_text: fullText,
      tags: tags.trim() || null,
    })
    setEditing(false)
    onChange()
  }

  const remove = async () => {
    await api.deleteStory(story.id)
    onChange()
  }

  if (editing) {
    return (
      <li className="bg-white p-4 rounded shadow space-y-2">
        <input className="input" value={title} onChange={(e) => setTitle(e.target.value)} />
        <textarea
          className="input h-28"
          value={fullText}
          onChange={(e) => setFullText(e.target.value)}
        />
        <input className="input" value={tags} onChange={(e) => setTags(e.target.value)} />
        <div className="flex gap-3">
          <button onClick={save} className="bg-blue-600 text-white px-3 py-1.5 rounded hover:bg-blue-700">
            Save
          </button>
          <button onClick={() => setEditing(false)} className="text-gray-600 px-3 py-1.5">
            Cancel
          </button>
        </div>
      </li>
    )
  }

  return (
    <li className="bg-white p-4 rounded shadow">
      <div className="flex items-start justify-between">
        <h3 className="font-semibold">{story.title}</h3>
        <div className="flex gap-3 text-sm">
          <button onClick={() => setEditing(true)} className="text-blue-600 hover:underline">
            Edit
          </button>
          <button onClick={remove} className="text-red-600 hover:underline">
            Delete
          </button>
        </div>
      </div>
      <p className="text-sm text-gray-700 mt-1 whitespace-pre-wrap">{story.full_text}</p>
      {parseTags(story.tags).length > 0 && (
        <div className="flex flex-wrap gap-1 mt-2">
          {parseTags(story.tags).map((t) => (
            <span key={t} className="bg-gray-200 text-gray-700 px-2 py-0.5 rounded text-xs">
              {t}
            </span>
          ))}
        </div>
      )}
    </li>
  )
}
