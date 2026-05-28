'use client'

import Link from 'next/link'
import { usePathname } from 'next/navigation'
import { MessageSquare, BarChart2, Mic } from 'lucide-react'

const LINKS = [
  { href: '/chat',  label: 'Чат',        icon: MessageSquare },
  { href: '/stats', label: 'Статистика', icon: BarChart2 },
  { href: '/voice', label: 'Голос',      icon: Mic },
]

export default function Navbar() {
  const pathname = usePathname()

  return (
    <nav className="sticky top-0 z-50 border-b border-white/5 bg-zinc-950/75 backdrop-blur-xl">
      <div className="mx-auto flex h-14 max-w-7xl items-center justify-between px-4 sm:px-6">

        {/* Logo */}
        <Link href="/chat" className="flex items-center gap-2.5 group">
          <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-indigo-500 shadow-lg shadow-indigo-500/30 transition-transform group-hover:scale-105">
            <span className="text-xs font-bold text-white">K</span>
          </div>
          <span className="text-sm font-semibold text-zinc-100">
            Korter <span className="text-zinc-500">Almaty</span>
          </span>
        </Link>

        {/* Nav links */}
        <div className="flex items-center gap-0.5">
          {LINKS.map(({ href, label, icon: Icon }) => {
            const active = pathname.startsWith(href)
            return (
              <Link
                key={href}
                href={href}
                className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium transition-all ${
                  active
                    ? 'bg-indigo-500/10 text-indigo-400 ring-1 ring-inset ring-indigo-500/20'
                    : 'text-zinc-400 hover:bg-white/5 hover:text-zinc-200'
                }`}
              >
                <Icon size={14} strokeWidth={active ? 2.5 : 2} />
                <span className="hidden sm:inline">{label}</span>
              </Link>
            )
          })}
        </div>

        {/* Status badge */}
        <div className="hidden items-center gap-1.5 sm:flex">
          <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-green-400" />
          <span className="text-xs text-zinc-600">242 ЖК · korter.kz</span>
        </div>
      </div>
    </nav>
  )
}
