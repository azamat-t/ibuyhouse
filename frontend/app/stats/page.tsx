'use client'

import { useEffect, useState } from 'react'
import {
  BarChart, Bar, XAxis, YAxis, Tooltip,
  ResponsiveContainer, Cell,
} from 'recharts'
import {
  Building2, CheckCircle, HardHat, FileText,
  ShoppingBag, ExternalLink, Loader2, AlertTriangle,
} from 'lucide-react'
import { getStats, type StatsResponse, type ListingRow } from '@/lib/api'

const STATUS_RU: Record<string, string> = {
  ready: 'Сдан', construction: 'Строится', project: 'Проект',
}
const STATUS_COLOR: Record<string, string> = {
  ready: '#22c55e', construction: '#6366f1', project: '#f59e0b',
}

/* ── Tooltip shared style ────────────────────────────────── */
const tooltipStyle = {
  contentStyle: {
    background: '#18181b',
    border: '1px solid rgba(255,255,255,0.07)',
    borderRadius: 10,
    color: '#f4f4f5',
    fontSize: 12,
  },
  cursor: { fill: 'rgba(255,255,255,0.03)' },
}

export default function StatsPage() {
  const [data, setData] = useState<StatsResponse | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    getStats().then(setData).catch(e => setError(e.message))
  }, [])

  if (error)  return <ErrorState message={error} />
  if (!data)  return <LoadingState />

  const { totals, prices, districts, cheapest, most_expensive } = data

  const statusChartData = [
    { name: 'Сдан',     value: totals.ready,    color: STATUS_COLOR.ready },
    { name: 'Строится', value: totals.building,  color: STATUS_COLOR.construction },
    { name: 'Проект',   value: totals.project,   color: STATUS_COLOR.project },
  ]

  const pFmt = (v: number) =>
    v >= 1_000_000_000
      ? `${(v / 1_000_000_000).toFixed(2)} млрд`
      : `${Math.round(v / 1_000_000)} млн`

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6">

      {/* Header */}
      <div className="mb-8">
        <h1 className="text-2xl font-bold text-zinc-100">Рынок новостроек Алматы</h1>
        <p className="mt-1 text-sm text-zinc-500">
          {totals.total} объектов · korter.kz
        </p>
      </div>

      {/* ── Metric cards ─────────────────────────────── */}
      <div className="mb-8 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        <MetricCard
          label="Всего ЖК" value={totals.total}
          icon={Building2} accent="indigo"
        />
        <MetricCard
          label="Сдано" value={totals.ready}
          sub={`${Math.round(totals.ready * 100 / totals.total)}%`}
          icon={CheckCircle} accent="green"
        />
        <MetricCard
          label="Строится" value={totals.building}
          sub={`${Math.round(totals.building * 100 / totals.total)}%`}
          icon={HardHat} accent="violet"
        />
        <MetricCard
          label="Проект" value={totals.project}
          icon={FileText} accent="amber"
        />
        <MetricCard
          label="В продаже" value={totals.on_sale}
          icon={ShoppingBag} accent="sky"
        />
      </div>

      {/* ── Charts row ───────────────────────────────── */}
      <div className="mb-6 grid gap-5 lg:grid-cols-2">

        {/* Status chart */}
        <ChartCard title="По статусу строительства">
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={statusChartData} barCategoryGap="45%" margin={{ top: 4, right: 8, left: -20, bottom: 0 }}>
              <XAxis dataKey="name" tick={{ fill: '#71717a', fontSize: 12 }} axisLine={false} tickLine={false} />
              <YAxis tick={{ fill: '#71717a', fontSize: 11 }} axisLine={false} tickLine={false} />
              <Tooltip {...tooltipStyle} formatter={(v: number) => [v, 'ЖК']} />
              <Bar dataKey="value" radius={[5, 5, 0, 0]}>
                {statusChartData.map((d, i) => <Cell key={i} fill={d.color} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>

        {/* Districts chart */}
        <ChartCard title="По районам (топ 10)">
          <ResponsiveContainer width="100%" height={220}>
            <BarChart
              data={districts} layout="vertical"
              barCategoryGap="25%"
              margin={{ top: 0, right: 8, left: 0, bottom: 0 }}
            >
              <XAxis type="number" tick={{ fill: '#71717a', fontSize: 11 }} axisLine={false} tickLine={false} />
              <YAxis
                type="category" dataKey="name"
                tick={{ fill: '#71717a', fontSize: 10 }}
                axisLine={false} tickLine={false} width={115}
              />
              <Tooltip {...tooltipStyle} formatter={(v: number) => [v, 'ЖК']} />
              <Bar dataKey="count" fill="#6366f1" radius={[0, 5, 5, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>
      </div>

      {/* ── Price section ────────────────────────────── */}
      <div className="mb-6">
        <ChartCard title="Ценовое распределение">
          {/* Percentile row */}
          <div className="mb-5 grid grid-cols-2 gap-3 sm:grid-cols-4">
            {[
              { label: 'Минимум',           value: pFmt(prices.min) },
              { label: '25-й перцентиль',   value: pFmt(prices.p25) },
              { label: 'Медиана',           value: pFmt(prices.median) },
              { label: 'Максимум',          value: pFmt(prices.max) },
            ].map(({ label, value }) => (
              <div key={label} className="rounded-lg bg-zinc-800/50 px-3 py-2.5">
                <p className="text-base font-semibold text-zinc-100">{value} ₸</p>
                <p className="mt-0.5 text-xs text-zinc-500">{label}</p>
              </div>
            ))}
          </div>

          <ResponsiveContainer width="100%" height={170}>
            <BarChart
              data={prices.distribution}
              barCategoryGap="30%"
              margin={{ top: 4, right: 8, left: -20, bottom: 0 }}
            >
              <XAxis dataKey="label" tick={{ fill: '#71717a', fontSize: 11 }} axisLine={false} tickLine={false} />
              <YAxis tick={{ fill: '#71717a', fontSize: 11 }} axisLine={false} tickLine={false} />
              <Tooltip {...tooltipStyle} formatter={(v: number) => [v, 'ЖК']} />
              <Bar dataKey="count" fill="#818cf8" radius={[5, 5, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>
      </div>

      {/* ── Listings tables ──────────────────────────── */}
      <div className="grid gap-5 lg:grid-cols-2">
        <ListingsTable title="Самые доступные ЖК" rows={cheapest} />
        <ListingsTable title="Самые дорогие ЖК"   rows={most_expensive} />
      </div>
    </div>
  )
}

/* ── Sub-components ─────────────────────────────────────────────────────── */

const ACCENT: Record<string, string> = {
  indigo: 'bg-indigo-500/10 text-indigo-400',
  green:  'bg-green-500/10  text-green-400',
  violet: 'bg-violet-500/10 text-violet-400',
  amber:  'bg-amber-500/10  text-amber-400',
  sky:    'bg-sky-500/10    text-sky-400',
}

function MetricCard({
  label, value, sub, icon: Icon, accent,
}: {
  label: string; value: number; sub?: string
  icon: React.ElementType; accent: string
}) {
  return (
    <div className="rounded-xl border border-white/5 bg-zinc-900/60 p-4 backdrop-blur-sm">
      <div className={`mb-3 inline-flex rounded-lg p-2 ${ACCENT[accent]}`}>
        <Icon size={16} />
      </div>
      <p className="text-2xl font-bold tabular-nums text-zinc-50">{value.toLocaleString()}</p>
      <p className="mt-0.5 text-xs text-zinc-500">
        {label}{sub ? <span className="ml-1 text-zinc-600">· {sub}</span> : null}
      </p>
    </div>
  )
}

function ChartCard({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="rounded-xl border border-white/5 bg-zinc-900/60 p-5 backdrop-blur-sm">
      <p className="mb-4 text-xs font-semibold uppercase tracking-wider text-zinc-500">{title}</p>
      {children}
    </div>
  )
}

function ListingsTable({ title, rows }: { title: string; rows: ListingRow[] }) {
  return (
    <div className="rounded-xl border border-white/5 bg-zinc-900/60 p-5 backdrop-blur-sm">
      <p className="mb-4 text-xs font-semibold uppercase tracking-wider text-zinc-500">{title}</p>
      <div className="space-y-1">
        {rows.map((l, i) => (
          <a
            key={l.id}
            href={l.url}
            target="_blank"
            rel="noopener noreferrer"
            className="group flex items-center gap-3 rounded-lg px-3 py-2.5 transition-colors hover:bg-white/4"
          >
            <span className="w-5 shrink-0 text-center text-xs text-zinc-700">{i + 1}</span>
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-medium text-zinc-200 group-hover:text-zinc-50 transition-colors">
                {l.name}
              </p>
              <p className="truncate text-xs text-zinc-600">{l.district}</p>
            </div>
            <div className="shrink-0 text-right">
              <p className="text-sm font-semibold text-zinc-200">{l.priceLabel} ₸</p>
              <p
                className="text-xs"
                style={{ color: STATUS_COLOR[l.status] ?? '#71717a' }}
              >
                {STATUS_RU[l.status] ?? l.status}
              </p>
            </div>
            <ExternalLink
              size={12}
              className="shrink-0 text-zinc-700 opacity-0 transition-opacity group-hover:opacity-100"
            />
          </a>
        ))}
      </div>
    </div>
  )
}

function LoadingState() {
  return (
    <div className="flex h-[60vh] items-center justify-center">
      <div className="text-center">
        <Loader2 size={28} className="mx-auto mb-3 animate-spin text-indigo-500" />
        <p className="text-sm text-zinc-500">Загрузка статистики…</p>
      </div>
    </div>
  )
}

function ErrorState({ message }: { message: string }) {
  return (
    <div className="flex h-[60vh] items-center justify-center px-4">
      <div className="max-w-sm rounded-xl border border-red-500/20 bg-red-500/5 p-6 text-center">
        <AlertTriangle size={24} className="mx-auto mb-3 text-red-400" />
        <p className="font-medium text-red-400">Ошибка загрузки</p>
        <p className="mt-1 text-xs text-zinc-500">{message}</p>
        <p className="mt-3 text-xs text-zinc-600">
          Запустите FastAPI: <code className="text-zinc-500">uvicorn api.server:app --port 8000</code>
        </p>
      </div>
    </div>
  )
}
