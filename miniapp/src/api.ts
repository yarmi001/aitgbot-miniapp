/**
 * Telegram WebApp SDK bootstrap + thin API client.
 *
 * Auth flow:
 * 1. On mount, read initData from window.Telegram.WebApp.
 * 2. InitData is sent to the FastAPI `/api/*` endpoints via `Authorization: tma <initData>`.
 * 3. Backend verifies HMAC-SHA256 signature against TELEGRAM_BOT_TOKEN — never trust a header alone.
 */

import type { Article, Stats, Topic, UserSettings } from './types'

declare global {
  interface Window {
    Telegram?: {
      WebApp?: {
        initData: string
        ready: () => void
        expand: () => void
        close: () => void
        themeParams: Record<string, string>
        colorScheme: 'light' | 'dark'
        HapticFeedback?: { impactOccurred: (style: 'light' | 'medium' | 'heavy') => void }
      }
    }
  }
}

const telegram = () => window.Telegram?.WebApp

export function getInitData(): string {
  return telegram()?.initData ?? ''
}

export function hasInitData(): boolean {
  return getInitData().length > 0
}

export function configureMiniApp() {
  const tw = telegram()
  if (!tw) return
  tw.ready()
  tw.expand()
  // Apply theme params to CSS variables so Tailwind's var(--…) lookups pick them up.
  for (const [k, v] of Object.entries(tw.themeParams || {})) {
    document.documentElement.style.setProperty(`--tg-theme-${camelToKebab(k)}`, v)
  }
}

function camelToKebab(s: string): string {
  return s.replace(/([A-Z])/g, '-$1').toLowerCase()
}

async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  if (hasInitData()) {
    headers.set('Authorization', `tma ${getInitData()}`)
  }
  const res = await fetch(`/api${path}`, { ...init, headers })
  if (!res.ok) {
    const body = await res.text().catch(() => '')
    throw new Error(`API ${path} → ${res.status}: ${body}`)
  }
  return res.json() as Promise<T>
}

export const api = {
  feed: (limit = 20, offset = 0) =>
    apiFetch<Article[]>(`/feed?limit=${limit}&offset=${offset}`),
  topics: () => apiFetch<Topic[]>(`/topics`),
  subscriptions: () => apiFetch<Topic[]>(`/subscriptions`),
  subscribe: (topic_id: number) =>
    apiFetch<{ ok: boolean }>(`/subscriptions`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ topic_id }),
    }),
  unsubscribe: (topic_id: number) =>
    apiFetch<{ ok: boolean }>(`/subscriptions/${topic_id}`, { method: 'DELETE' }),
  settings: () => apiFetch<UserSettings>(`/settings`),
  updateSettings: (body: Partial<UserSettings>) =>
    apiFetch<UserSettings>(`/settings`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  stats: () => apiFetch<Stats>(`/stats`),
  markRead: (article_id: number) =>
    apiFetch<{ ok: boolean; already: boolean }>(`/reads`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ article_id }),
    }),
}
