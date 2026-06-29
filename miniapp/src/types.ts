export type Topic = { id: number; name: string }

export type Article = {
  id: number
  url: string
  title: string
  summary?: string | null
  topic_id?: number | null
  topic?: Topic | null
  published_at?: string | null
}

export type Stats = {
  total_read: number
  top_topics: Topic[]
  stage3_ready: boolean
}

export type UserSettings = {
  digest_time?: string | null
  digest_count: number
}
