// Shared markdown-lite renderer for RAG answers.
// Handles: **bold**, - bullet, 1. numbered, plain lines.

export function MessageContent({ content }: { content: string }) {
  const lines = content.split('\n')
  return (
    <div className="space-y-1">
      {lines.map((line, i) => {
        if (!line.trim()) return <div key={i} className="h-1" />

        // Whole-line bold
        const boldOnly = line.match(/^\*\*(.+)\*\*$/)
        if (boldOnly) {
          return <p key={i} className="font-semibold text-zinc-100">{boldOnly[1]}</p>
        }

        // Bullet
        if (/^[-•*]\s/.test(line)) {
          return (
            <div key={i} className="flex items-start gap-2">
              <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-indigo-400/60" />
              <span>{line.slice(2)}</span>
            </div>
          )
        }

        // Numbered
        const numMatch = line.match(/^(\d+)\.\s(.*)/)
        if (numMatch) {
          return (
            <div key={i} className="flex items-start gap-2">
              <span className="shrink-0 text-xs font-bold text-indigo-400/70">{numMatch[1]}.</span>
              <span>{numMatch[2]}</span>
            </div>
          )
        }

        // Inline bold
        if (/\*\*[^*]+\*\*/.test(line)) {
          const parts = line.split(/(\*\*[^*]+\*\*)/)
          return (
            <p key={i}>
              {parts.map((p, j) =>
                p.startsWith('**') && p.endsWith('**')
                  ? <strong key={j} className="font-semibold text-zinc-100">{p.slice(2, -2)}</strong>
                  : p
              )}
            </p>
          )
        }

        return <p key={i}>{line}</p>
      })}
    </div>
  )
}
