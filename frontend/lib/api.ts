// All paths hit Next.js rewrites → proxied to FastAPI at :8000

export interface ChatResponse {
  answer: string
}

export interface ListingRow {
  id: number
  name: string
  price: number
  priceLabel: string
  status: string
  district: string
  url: string
}

export interface StatsResponse {
  totals: {
    total: number
    ready: number
    building: number
    project: number
    on_sale: number
  }
  prices: {
    min: number
    p25: number
    median: number
    p75: number
    max: number
    distribution: { label: string; count: number }[]
  }
  districts: { name: string; count: number }[]
  cheapest: ListingRow[]
  most_expensive: ListingRow[]
}

export async function chat(question: string, k = 6): Promise<ChatResponse> {
  const res = await fetch('/api/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question, k }),
  })
  if (!res.ok) {
    const text = await res.text()
    throw new Error(text || `HTTP ${res.status}`)
  }
  return res.json()
}

export async function getStats(): Promise<StatsResponse> {
  const res = await fetch('/api/stats')
  if (!res.ok) throw new Error(`HTTP ${res.status}`)
  return res.json()
}

export async function voiceQuery(
  file: File,
  k = 6,
): Promise<{ transcript: string; answer: string }> {
  const form = new FormData()
  form.append('file', file)
  const res = await fetch(`/api/voice?k=${k}`, { method: 'POST', body: form })
  if (!res.ok) {
    const text = await res.text()
    throw new Error(text || `HTTP ${res.status}`)
  }
  return res.json()
}
