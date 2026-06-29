import { useEffect, useState } from 'react'
import { api, configureMiniApp, hasInitData } from './api'
import type { Article, Stats, Topic, UserSettings } from './types'

type Tab = 'feed' | 'subs' | 'settings' | 'stats'

export default function App() {
  const [tab, setTab] = useState<Tab>('feed')
  const [auth, setAuth] = useState<boolean>(false)
  const [err, setErr] = useState<string | null>(null)

  useEffect(() => {
    configureMiniApp()
    setAuth(hasInitData())
  }, [])

  return (
    <main style={{ padding: '1rem', paddingBottom: '5rem' }}>
      {!auth && (
        <div className="card" style={{ borderLeft: '4px solid #f59e0b' }}>
          Это приложение работает только в Telegram. Откройте его через кнопку
          «Открыть Mini App» в боте.
        </div>
      )}
      {err && (
        <div className="card" style={{ borderLeft: '4px solid #ef4444' }}>
          Ошибка: {err}
        </div>
      )}

      {tab === 'feed' && <FeedTab onError={setErr} />}
      {tab === 'subs' && <SubsTab onError={setErr} />}
      {tab === 'settings' && <SettingsTab onError={setErr} />}
      {tab === 'stats' && <StatsTab onError={setErr} />}

      <nav className="tabs">
        {(['feed', 'subs', 'settings', 'stats'] as Tab[]).map((t) => (
          <button
            key={t}
            className={'tab' + (tab === t ? ' active' : '')}
            onClick={() => setTab(t)}
          >
            {t === 'feed' && '📰 Лента'}
            {t === 'subs' && '🗂 Подписки'}
            {t === 'settings' && '⚙️ Настройки'}
            {t === 'stats' && '📊 Стата'}
          </button>
        ))}
      </nav>
    </main>
  )
}

function FeedTab({ onError }: { onError: (e: string | null) => void }) {
  const [items, setItems] = useState<Article[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    api
      .feed()
      .then(setItems)
      .catch((e) => onError(String(e)))
      .finally(() => setLoading(false))
  }, [])

  async function openArticle(a: Article) {
    try {
      await api.markRead(a.id)
    } catch {
      // best-effort — reading log is non-critical
    }
    window.open(a.url, '_blank')
  }

  if (loading) return <p>Загрузка...</p>
  if (items.length === 0)
    return <div className="card">Пока нет статей. Подпишись на темы во вкладке "Подписки".</div>

  return (
    <section>
      {items.map((a) => (
        <article key={a.id} className="card">
          {a.topic && <span className="tag">{a.topic.name}</span>}
          <h3 style={{ margin: '0.5rem 0 0.25rem' }}>{a.title}</h3>
          {a.summary && <p style={{ margin: '0.25rem 0 0.75rem', opacity: 0.85 }}>{a.summary}</p>}
          <button className="btn" onClick={() => openArticle(a)}>
            Читать оригинал
          </button>
        </article>
      ))}
    </section>
  )
}

function SubsTab({ onError }: { onError: (e: string | null) => void }) {
  const [all, setAll] = useState<Topic[]>([])
  const [mine, setMine] = useState<Topic[]>([])
  const [busy, setBusy] = useState(false)

  async function load() {
    try {
      const [a, m] = await Promise.all([api.topics(), api.subscriptions()])
      setAll(a)
      setMine(m)
    } catch (e) {
      onError(String(e))
    }
  }

  useEffect(() => { load() }, [])

  async function toggle(t: Topic, on: boolean) {
    setBusy(true)
    try {
      if (on) await api.unsubscribe(t.id)
      else await api.subscribe(t.id)
      await load()
    } catch (e) {
      onError(String(e))
    } finally {
      setBusy(false)
    }
  }

  const mineIds = new Set(mine.map((t) => t.id))
  return (
    <section>
      <h2 style={{ marginTop: 0 }}>Подписки</h2>
      {all.length === 0 && <div className="card">Тем пока нет.</div>}
      {all.map((t) => {
        const on = mineIds.has(t.id)
        return (
          <div key={t.id} className="card" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <span>{t.name}</span>
            <label className="toggle">
              <input
                type="checkbox"
                disabled={busy}
                checked={on}
                onChange={(e) => toggle(t, on)}
              />
              <span className="slider" />
            </label>
          </div>
        )
      })}
    </section>
  )
}

function SettingsTab({ onError }: { onError: (e: string | null) => void }) {
  const [s, setS] = useState<UserSettings | null>(null)
  const [time, setTime] = useState('')
  const [count, setCount] = useState(5)
  const [savedMsg, setSavedMsg] = useState<string | null>(null)

  useEffect(() => {
    api
      .settings()
      .then((cfg) => {
        setS(cfg)
        setTime(cfg.digest_time ?? '')
        setCount(cfg.digest_count)
      })
      .catch((e) => onError(String(e)))
  }, [])

  async function save() {
    try {
      const body: { digest_time?: string | null; digest_count?: number } = { digest_count: count }
      if (time) body.digest_time = time
      else body.digest_time = null
      const updated = await api.updateSettings(body)
      setS(updated)
      setSavedMsg('Сохранено')
      setTimeout(() => setSavedMsg(null), 2000)
    } catch (e) {
      onError(String(e))
    }
  }

  if (!s) return <p>Загрузка...</p>
  return (
    <section>
      <h2 style={{ marginTop: 0 }}>Настройки рассылки</h2>
      <div className="card">
        <label style={{ display: 'block', fontSize: '0.8rem', opacity: 0.85 }}>
          Время дайджеста (UTC)
        </label>
        <input
          type="time"
          value={time || '09:00'}
          onChange={(e) => setTime(e.target.value)}
          style={{ margin: '0.5rem 0 1rem', width: '100%', padding: '0.5rem', borderRadius: '0.375rem' }}
        />
        <label style={{ display: 'block', fontSize: '0.8rem', opacity: 0.85 }}>
          Количество статей (1–50)
        </label>
        <input
          type="number"
          min={1}
          max={50}
          value={count}
          onChange={(e) => setCount(Number(e.target.value))}
          style={{ margin: '0.5rem 0 1rem', width: '100%', padding: '0.5rem', borderRadius: '0.375rem' }}
        />
        <button className="btn" onClick={save}>
          Сохранить
        </button>
        {savedMsg && <span style={{ marginLeft: '0.5rem', fontSize: '0.85rem' }}>{savedMsg}</span>}
      </div>
      <div className="card" style={{ fontSize: '0.85rem', opacity: 0.85 }}>
        Оставь время пустым и сохрани — рассылка выключится. Разрешено формата <b>HH:MM</b> UTC.
      </div>
    </section>
  )
}

function StatsTab({ onError }: { onError: (e: string | null) => void }) {
  const [s, setS] = useState<Stats | null>(null)
  useEffect(() => {
    api.stats().then(setS).catch((e) => onError(String(e)))
  }, [])
  if (!s) return <p>Загрузка...</p>
  return (
    <section>
      <h2 style={{ marginTop: 0 }}>Статистика</h2>
      <div className="card">
        <div style={{ fontSize: '2rem', fontWeight: 700 }}>{s.total_read}</div>
        <div style={{ opacity: 0.85 }}>прочитано статей</div>
      </div>
      <div className="card">
        <h3 style={{ marginTop: 0 }}>Топ-3 темы</h3>
        {s.top_topics.length === 0 && <div>Пока пусто. Открой несколько статей в ленте.</div>}
        {s.top_topics.map((t, i) => (
          <div key={t.id} style={{ display: 'flex', justifyContent: 'space-between', padding: '0.25rem 0' }}>
            <span>{i + 1}. {t.name}</span>
          </div>
        ))}
      </div>
    </section>
  )
}
