'use client'

import { useState, useRef, useEffect, useCallback } from 'react'
import { Send, Loader2, MessageSquare, Sparkles, Trash2 } from 'lucide-react'
import { chat } from '@/lib/api'
import { MessageContent } from '@/components/MessageContent'

interface Message {
  role: 'user' | 'assistant'
  content: string
}

const EXAMPLES = [
  'ЖК до 20 млн, уже сданные',
  'Новостройки в Бостандыкском районе',
  'Что строит BAZIS-A?',
  'Сравни Mereke и Medeu City',
  'Самые дорогие ЖК Алматы',
  'ЖК с горным видом',
  'Сколько ЖК на стадии проекта?',
  'BI Group — все жилые комплексы',
]

export default function ChatPage() {
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [k, setK] = useState(6)
  const bottomRef = useRef<HTMLDivElement>(null)
  const textareaRef = useRef<HTMLTextAreaElement>(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, loading])

  // Auto-resize textarea
  useEffect(() => {
    const el = textareaRef.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = Math.min(el.scrollHeight, 120) + 'px'
  }, [input])

  const sendMessage = useCallback(async (text: string) => {
    const q = text.trim()
    if (!q || loading) return
    setMessages(prev => [...prev, { role: 'user', content: q }])
    setInput('')
    setLoading(true)
    try {
      const { answer } = await chat(q, k)
      setMessages(prev => [...prev, { role: 'assistant', content: answer }])
    } catch (e) {
      setMessages(prev => [
        ...prev,
        { role: 'assistant', content: `Ошибка: ${e instanceof Error ? e.message : 'Неизвестная ошибка'}` },
      ])
    } finally {
      setLoading(false)
    }
  }, [loading, k])

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      sendMessage(input)
    }
  }

  return (
    <div className="flex h-[calc(100vh-56px)] max-w-7xl mx-auto">

      {/* ── Sidebar ─────────────────────────────────────── */}
      <aside className="hidden w-64 shrink-0 flex-col border-r border-white/5 p-4 lg:flex">
        <p className="mb-3 text-[10px] font-semibold uppercase tracking-widest text-zinc-600">
          Примеры запросов
        </p>
        <div className="flex flex-col gap-1">
          {EXAMPLES.map(ex => (
            <button
              key={ex}
              onClick={() => sendMessage(ex)}
              disabled={loading}
              className="rounded-lg px-3 py-2 text-left text-xs text-zinc-500 transition-colors hover:bg-white/5 hover:text-zinc-200 disabled:cursor-not-allowed disabled:opacity-40"
            >
              {ex}
            </button>
          ))}
        </div>

        <div className="mt-auto space-y-4 pt-4 border-t border-white/5">
          <div>
            <div className="mb-2 flex items-center justify-between">
              <p className="text-[10px] font-semibold uppercase tracking-widest text-zinc-600">
                Глубина поиска (k)
              </p>
              <span className="rounded bg-indigo-500/10 px-1.5 py-0.5 text-xs font-bold text-indigo-400">
                {k}
              </span>
            </div>
            <input
              type="range" min={1} max={15} value={k}
              onChange={e => setK(Number(e.target.value))}
              className="w-full accent-indigo-500"
            />
            <p className="mt-1 text-[10px] text-zinc-700">k=6 оптимально (A/B)</p>
          </div>

          {messages.length > 0 && (
            <button
              onClick={() => setMessages([])}
              className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-xs text-zinc-600 transition-colors hover:bg-white/5 hover:text-zinc-400"
            >
              <Trash2 size={12} /> Очистить историю
            </button>
          )}
        </div>
      </aside>

      {/* ── Chat area ───────────────────────────────────── */}
      <div className="flex flex-1 flex-col overflow-hidden">

        {/* Messages */}
        <div className="flex-1 overflow-y-auto px-4 py-6">
          {messages.length === 0 ? (
            <EmptyState onSelect={sendMessage} loading={loading} />
          ) : (
            <div className="mx-auto max-w-3xl space-y-5">
              {messages.map((msg, i) => (
                <ChatMessage key={i} message={msg} />
              ))}
              {loading && <TypingIndicator />}
              <div ref={bottomRef} />
            </div>
          )}
        </div>

        {/* Input bar */}
        <div className="shrink-0 border-t border-white/5 bg-zinc-950/60 px-4 py-4 backdrop-blur-sm">
          <div className="mx-auto max-w-3xl">
            <div className="flex items-end gap-3 rounded-xl border border-white/8 bg-zinc-900/80 px-4 py-3 ring-0 transition-all focus-within:border-indigo-500/40 focus-within:ring-1 focus-within:ring-indigo-500/20">
              <textarea
                ref={textareaRef}
                value={input}
                onChange={e => setInput(e.target.value)}
                onKeyDown={handleKeyDown}
                placeholder="Задайте вопрос о новостройках Алматы…"
                rows={1}
                className="flex-1 resize-none bg-transparent text-sm leading-relaxed text-zinc-100 placeholder:text-zinc-600 focus:outline-none"
                style={{ maxHeight: 120 }}
              />
              <button
                onClick={() => sendMessage(input)}
                disabled={!input.trim() || loading}
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-indigo-500 shadow-lg shadow-indigo-500/20 transition-all hover:bg-indigo-400 hover:shadow-indigo-400/30 disabled:cursor-not-allowed disabled:opacity-40 disabled:shadow-none"
              >
                {loading
                  ? <Loader2 size={14} className="animate-spin text-white" />
                  : <Send size={14} className="text-white" />
                }
              </button>
            </div>
            <p className="mt-1.5 text-center text-[10px] text-zinc-700">
              Enter — отправить · Shift+Enter — новая строка
            </p>
          </div>
        </div>
      </div>
    </div>
  )
}

/* ── Sub-components ─────────────────────────────────────────────────────── */

function EmptyState({ onSelect, loading }: { onSelect: (q: string) => void; loading: boolean }) {
  return (
    <div className="flex h-full flex-col items-center justify-center gap-8 py-12">
      <div className="text-center">
        <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-indigo-500/10 ring-1 ring-indigo-500/20">
          <MessageSquare size={22} className="text-indigo-400" />
        </div>
        <h2 className="text-xl font-bold text-zinc-100">Помощник по недвижимости</h2>
        <p className="mt-1.5 text-sm text-zinc-500">
          242 ЖК Алматы · korter.kz · Claude + RAG
        </p>
      </div>

      <div className="grid w-full max-w-xl grid-cols-1 gap-2 sm:grid-cols-2">
        {EXAMPLES.slice(0, 6).map(ex => (
          <button
            key={ex}
            onClick={() => onSelect(ex)}
            disabled={loading}
            className="group rounded-xl border border-white/6 bg-zinc-900/60 px-4 py-3 text-left transition-all hover:border-indigo-500/30 hover:bg-zinc-800/60 disabled:opacity-50"
          >
            <Sparkles size={11} className="mb-1.5 text-indigo-500/70 transition-opacity group-hover:opacity-100 opacity-50" />
            <p className="text-sm text-zinc-400 group-hover:text-zinc-200 transition-colors">{ex}</p>
          </button>
        ))}
      </div>
    </div>
  )
}

function ChatMessage({ message }: { message: Message }) {
  const isUser = message.role === 'user'
  return (
    <div className={`flex animate-slide-up gap-3 ${isUser ? 'flex-row-reverse' : ''}`}>
      {/* Avatar */}
      <div className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-[10px] font-bold ${
        isUser
          ? 'bg-indigo-500 text-white shadow-md shadow-indigo-500/30'
          : 'bg-zinc-800 text-zinc-400 ring-1 ring-white/5'
      }`}>
        {isUser ? 'Вы' : 'AI'}
      </div>

      {/* Bubble */}
      <div className={`max-w-[82%] rounded-2xl px-4 py-3 text-sm leading-relaxed ${
        isUser
          ? 'rounded-tr-sm border border-indigo-500/20 bg-indigo-500/10 text-zinc-100'
          : 'rounded-tl-sm border border-white/5 bg-zinc-900/80 text-zinc-300'
      }`}>
        <MessageContent content={message.content} />
      </div>
    </div>
  )
}


function TypingIndicator() {
  return (
    <div className="flex animate-fade-in gap-3">
      <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-zinc-800 text-[10px] font-bold text-zinc-400 ring-1 ring-white/5">
        AI
      </div>
      <div className="flex items-center gap-1 rounded-2xl rounded-tl-sm border border-white/5 bg-zinc-900/80 px-4 py-3">
        <span className="typing-dot" />
        <span className="typing-dot" />
        <span className="typing-dot" />
      </div>
    </div>
  )
}
