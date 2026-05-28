'use client'

import { useState, useRef, useCallback } from 'react'
import { Mic, Upload, Loader2, CheckCircle2, AlertTriangle, RotateCcw } from 'lucide-react'
import { voiceQuery } from '@/lib/api'
import { MessageContent } from '@/components/MessageContent'

type Status = 'idle' | 'loading' | 'done' | 'error'

const SUPPORTED = 'mp3, wav, m4a, ogg, webm, aiff'

export default function VoicePage() {
  const [file, setFile]         = useState<File | null>(null)
  const [dragging, setDragging] = useState(false)
  const [status, setStatus]     = useState<Status>('idle')
  const [transcript, setTranscript] = useState('')
  const [answer, setAnswer]     = useState('')
  const [errorMsg, setErrorMsg] = useState('')
  const [k, setK]               = useState(6)

  const inputRef  = useRef<HTMLInputElement>(null)
  const audioUrl  = file ? URL.createObjectURL(file) : null

  const pickFile = (f: File) => {
    setFile(f)
    setStatus('idle')
    setTranscript('')
    setAnswer('')
    setErrorMsg('')
  }

  const onDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault()
    setDragging(false)
    const f = e.dataTransfer.files[0]
    if (f) pickFile(f)
  }, [])

  const handleSubmit = async () => {
    if (!file) return
    setStatus('loading')
    setTranscript('')
    setAnswer('')
    setErrorMsg('')
    try {
      const result = await voiceQuery(file, k)
      setTranscript(result.transcript)
      setAnswer(result.answer)
      setStatus('done')
    } catch (e) {
      setErrorMsg(e instanceof Error ? e.message : 'Неизвестная ошибка')
      setStatus('error')
    }
  }

  const reset = () => {
    setFile(null)
    setStatus('idle')
    setTranscript('')
    setAnswer('')
    setErrorMsg('')
  }

  return (
    <div className="mx-auto max-w-2xl px-4 py-10 sm:px-6">

      {/* Header */}
      <div className="mb-8 text-center">
        <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-indigo-500/10 ring-1 ring-indigo-500/20">
          <Mic size={22} className="text-indigo-400" />
        </div>
        <h1 className="text-2xl font-bold text-zinc-100">Голосовой запрос</h1>
        <p className="mt-2 text-sm text-zinc-500">
          Загрузите аудио · Whisper распознает речь · RAG найдёт ЖК
        </p>
      </div>

      {/* Drop zone */}
      <div
        onDragOver={e => { e.preventDefault(); setDragging(true) }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        onClick={() => !file && inputRef.current?.click()}
        className={`mb-5 cursor-pointer rounded-2xl border-2 border-dashed px-8 py-11 text-center transition-all ${
          dragging
            ? 'border-indigo-500 bg-indigo-500/5 scale-[1.01]'
            : file
            ? 'cursor-default border-green-500/30 bg-green-500/4'
            : 'border-white/8 hover:border-white/16 hover:bg-white/2'
        }`}
      >
        <input
          ref={inputRef}
          type="file"
          accept=".mp3,.wav,.m4a,.ogg,.webm,.aiff,.mp4"
          className="hidden"
          onChange={e => e.target.files?.[0] && pickFile(e.target.files[0])}
        />

        {file ? (
          <>
            <CheckCircle2 size={30} className="mx-auto mb-3 text-green-400" />
            <p className="font-semibold text-zinc-200">{file.name}</p>
            <p className="mt-1 text-xs text-zinc-500">
              {(file.size / 1024).toFixed(0)} KB
            </p>
            <button
              onClick={e => { e.stopPropagation(); inputRef.current?.click() }}
              className="mt-3 text-xs text-zinc-600 underline hover:text-zinc-400 transition-colors"
            >
              Выбрать другой файл
            </button>
          </>
        ) : (
          <>
            <Upload size={28} className="mx-auto mb-3 text-zinc-600" />
            <p className="font-medium text-zinc-400">Перетащите файл или нажмите</p>
            <p className="mt-1 text-xs text-zinc-600">{SUPPORTED}</p>
          </>
        )}
      </div>

      {/* Audio player */}
      {audioUrl && (
        <div className="mb-5 rounded-xl border border-white/5 bg-zinc-900/70 p-4">
          <p className="mb-2 text-[10px] font-semibold uppercase tracking-widest text-zinc-600">
            Предпросмотр
          </p>
          <audio controls src={audioUrl} className="w-full" />
        </div>
      )}

      {/* k slider */}
      <div className="mb-5 flex items-center gap-4 rounded-xl border border-white/5 bg-zinc-900/70 px-4 py-3">
        <span className="text-xs text-zinc-600">k</span>
        <input
          type="range" min={1} max={15} value={k}
          onChange={e => setK(Number(e.target.value))}
          className="flex-1 accent-indigo-500"
        />
        <span className="w-6 text-center text-sm font-bold text-indigo-400">{k}</span>
      </div>

      {/* Submit */}
      <button
        onClick={handleSubmit}
        disabled={!file || status === 'loading'}
        className="w-full rounded-xl bg-indigo-500 py-3 text-sm font-semibold text-white shadow-lg shadow-indigo-500/20 transition-all hover:bg-indigo-400 hover:shadow-indigo-400/30 disabled:cursor-not-allowed disabled:opacity-50 disabled:shadow-none"
      >
        {status === 'loading' ? (
          <span className="flex items-center justify-center gap-2">
            <Loader2 size={15} className="animate-spin" />
            {transcript ? 'Поиск ЖК…' : 'Распознавание речи…'}
          </span>
        ) : (
          'Распознать и найти'
        )}
      </button>

      {/* ── Results ──────────────────────────────────── */}

      {status === 'error' && (
        <div className="mt-6 animate-fade-in rounded-xl border border-red-500/20 bg-red-500/5 p-4">
          <div className="flex items-center gap-2 text-sm font-medium text-red-400">
            <AlertTriangle size={15} /> Ошибка
          </div>
          <p className="mt-1 text-xs text-zinc-500">{errorMsg}</p>
        </div>
      )}

      {transcript && (
        <div className="mt-6 animate-fade-in rounded-xl border border-indigo-500/15 bg-indigo-500/5 p-4">
          <p className="mb-1.5 text-[10px] font-semibold uppercase tracking-widest text-indigo-400/70">
            Распознанный текст (Whisper)
          </p>
          <p className="text-sm font-medium text-indigo-200">"{transcript}"</p>
        </div>
      )}

      {answer && (
        <div className="mt-4 animate-fade-in rounded-xl border border-white/5 bg-zinc-900/70 p-5">
          <p className="mb-3 text-[10px] font-semibold uppercase tracking-widest text-zinc-600">
            Ответ
          </p>
          <div className="text-sm leading-relaxed text-zinc-300">
            <MessageContent content={answer} />
          </div>
        </div>
      )}

      {status === 'done' && (
        <button
          onClick={reset}
          className="mt-5 flex w-full items-center justify-center gap-2 rounded-xl border border-white/5 py-3 text-sm text-zinc-500 transition-colors hover:bg-white/3 hover:text-zinc-300"
        >
          <RotateCcw size={14} /> Новый запрос
        </button>
      )}

      {/* macOS tip */}
      <div className="mt-8 rounded-xl border border-white/5 bg-zinc-900/40 p-4">
        <p className="mb-2 text-[10px] font-semibold uppercase tracking-widest text-zinc-600">
          Тестовый аудиофайл на macOS
        </p>
        <code className="block rounded-lg bg-zinc-800/60 px-3 py-2.5 text-xs leading-relaxed text-zinc-400">
          say -v Milena "Какие ЖК уже сданы в Медеуском районе?" -o query.aiff
        </code>
      </div>
    </div>
  )
}
