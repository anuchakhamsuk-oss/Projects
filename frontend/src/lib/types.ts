/** Shapes returned by the local API. Money is integer satang; days are YYYY-MM-DD. */
export type Bi = { en: string; th: string }
export type Money = { revenue: number; expense: number; profit: number }
export type Totals = Money & { margin_pct: number | null; minutes: number; time_cost: number; profit_after_time: number; profit_per_hour: number | null }
export type Finance = {
  days: number; current: Totals; previous: Totals; daily: (Money & { day: string })[]
  by_engine: (Money & { key: string })[]; by_category: (Money & { key: string })[]
  by_account: (Money & { key: number | null; name: string | null; platform: string | null; minutes: number })[]
  monthly: (Money & { month: string })[]
  target: { revenue: number; targets: number[]; target: number; pct: number; days_left: number; needed_per_day: number; pace_month_end: number | null }
}
export type Action = Bi & { code: string; link: string; value: number; minutes: number; engine: string; score: number }
export type Pipeline = { stages: { stage: string; count: number; value: number; weighted: number }[]; open_weighted: number; win_rate_pct: number | null }
export type Overview = { finance: Finance; actions: Action[]; pipeline: Pipeline; accounts: number; published: number; has_data: boolean }
export type Tx = { id: number; day: string; kind: string; amount: number; engine: string; category: string; description: string; source: string; voided: boolean }
export type TimeRow = { id: number; day: string; minutes: number; engine: string; account_id: number | null; note: string }
export type Platform = { key: string; name: string; id_label: string; api: boolean; publishes: boolean }
export type Strategy = { topics: string[]; formats: string[]; posting_hours: number[]; weekly_target: number; audience: string; board_id?: string; topic_weights: Record<string, number>; format_weights: Record<string, number> }
export type Account = {
  id: number; platform: string; platform_account_id: string; name: string; handle: string; owner_email: string; niche: string; language: string; status: string; mode: string
  can_read: boolean; can_publish: boolean; auto_publish: boolean; verified_at: string | null; health: string; health_detail: { issues?: string[]; connection?: string }; health_checked_at: string | null
  strategy: Strategy; allocation: number; notes: string; can_api_publish: boolean; can_connect: boolean
  followers: number | null; follower_change: number | null; views: number | null; published: number; revenue: number; profit: number; minutes: number; profit_per_hour: number | null; rank?: number
}
export type Growth = {
  accounts: { id: number; name: string; platform: string; series: { day: string; followers: number | null; views: number | null; ctr_pct: number | null; avg_view_pct: number | null }[] }[]
  posts: { id: number; title: string; topic: string; format: string; account: string; account_id: number; platform: string; url: string; published_at: string; views: number | null; likes: number | null; comments: number | null; shares: number | null; ctr_pct: number | null; avg_view_pct: number | null; as_of: string | null }[]
  slots: { weekday: number; hour: number; posts: number; avg_views: number }[]
}
export type Brief = { points?: string[]; problem?: string; result?: string; caution?: string; audience?: string; hook?: string; cta?: string; keywords?: string[] }
export type Content = {
  id: number; title: string; topic: string; format: string; engine: string; language: string; aspect: string; target_seconds: number; brief: Brief
  script: { kind: string; text: string; seconds: number }[]; meta: { plan?: { slot: string; account_id: number }; platforms?: Record<string, { title: string; caption: string }>; tags?: string[] }; status: string
  quality: { passed?: boolean; checks?: { code: string; ok: boolean; blocking: boolean; detail: string }[] }
  affiliate_product_id: number | null; video_asset_id: number | null; thumb_asset_id: number | null; created_at: string; publications?: Pub[]
}
export type ContentOptions = { formats: ({ key: string } & Bi)[]; aspects: string[]; themes: { key: string; colors: string[] }[]; commands: string[] }
export type Asset = { id: number; kind: string; filename: string; bytes: number; width: number | null; height: number | null; seconds: number | null; origin: string; rights_confirmed: boolean; rights_note: string; created_at: string }
export type Pub = {
  id: number; content_id: number; account_id: number; title: string; caption: string; tags: string[]; scheduled_at: string; status: string; mode: string; url: string; error: string; package_path: string
  published_at: string | null; account_name: string; platform: string; content_title: string; expected_account_ref: string
}
export type Lead = {
  id: number; business: string; contact_name: string; phone: string; email: string; website: string; social: string; category: string; area: string; need: string; budget: number | null; source: string; stage: string
  score: number; score_reasons: (Bi & { points: number })[]; value: number; do_not_contact: boolean; next_action: string; next_action_at: string | null; notes: string; created_at: string
}
export type Proposal = { id: number; title: string; total: number; body: string; status: string; valid_until: string; created_at: string }
export type Project = { id: number; lead_id: number; name: string; value: number; due: string | null; status: string; tasks: { title: string; done: boolean }[]; paid: number }
export type LeadFull = Lead & { activities: { id: number; kind: string; body: string; created_at: string }[]; proposals: Proposal[]; projects: Project[] }
export type Service = { id: number; name: string; description: string; price: number; delivery_days: number; deliverables: string[]; active: boolean }
export type AffProduct = {
  id: number; name: string; network: string; category: string; url: string; price: number; commission_pct: number; status: string; facts: string[]; rating: number | null; sold: number | null
  commission_per_order: number; clicks: number; orders: number; commission: number; conversion_pct: number; expected_per_100_clicks: number; score: number; basis: string
}
export type AffLink = { id: number; code: string; url: string; product: string; account: string | null; clicks: number; orders: number; commission: number }
export type ShopItem = {
  id: number; sku: string; name: string; description: string; price: number; cost: number; fee_pct: number; stock: number; reorder_point: number; lead_days: number; status: string; account_id: number | null; account: string | null
  unit_profit: number; margin_pct: number | null; sold_per_day: number; days_left: number | null; reorder_qty: number; sold: number; profit: number
}
export type ShopOrder = { id: number; order_ref: string; product: string; day: string; qty: number; amount: number; fees: number; cost: number; status: string }
export type Digital = {
  products: { id: number; name: string; kind: string; description: string; price: number; asset_id: number | null; checkout_url: string; license_keys: boolean; status: string; sales: number; net: number }[]
  orders: { id: number; order_ref: string; product_id: number; product: string; amount: number; fee: number; buyer_name: string; buyer_contact: string; status: string; license_key: string; delivery: { file?: string; message?: string }; created_at: string }[]
}
export type Opportunity = {
  id: number; title: string; engine: string; description: string; demand: number; competition: number; fit: number; est_monthly_revenue: number; est_cost: number; est_hours: number; confidence: number; evidence: string
  score: number; score_parts: Record<string, number>; status: string
}
export type Signal = { id: number; title: string; url: string; summary: string; traffic: number | null; relevance: number; matched: string[]; flagged: boolean; source: string; created_at: string }
export type Feed = { id: number; name: string; url: string; enabled: boolean; last_ok_at: string | null; last_error: string }
export type Decision = {
  id: number; rule: string; subject: string; subject_name: string; change: { field: string; before: unknown; after: unknown }; why: Bi; evidence: Record<string, unknown>; expected: { metric?: string; lift_pct?: number }
  rollback_when: Bi & { drop_pct: number; after_days: number }; baseline: number; status: string; review_at: string | null; outcome: Record<string, unknown>; closed_at: string | null; created_at: string
}
export type Param = { id: number; key: string; title: Bi; value: number; default: number; minimum: number; maximum: number; max_step: number; auto: boolean }
export type Decisions = { items: Decision[]; last_run: { at: string; observations: number; decisions: number[]; skipped: (Bi & { rule: string; subject: string })[] } | null; parameters: Param[]; autonomy: boolean }
export type Experiment = {
  id: number; name: string; hypothesis: string; engine: string; metric: string; min_sample: number; max_days: number; budget: number; variants: { name: string; trials: number; successes: number }[]; status: string
  result: { verdict?: string; winner?: string | null; progress_pct?: number; alpha?: number; comparisons?: { name: string; p_value: number; diff: number; low: number; high: number; significant: boolean }[] }; created_at: string
}
export type Job = {
  id: number; kind: string; title: Bi; status: string; progress: number; note: string; error: string; result: unknown; attempts: number; max_attempts: number; resource: string; run_at: string
  started_at: string | null; finished_at: string | null; created_at: string; cancel_requested: boolean; logs?: { id: number; at: string; level: string; message: string }[]
}
export type Jobs = { items: Job[]; counts: Record<string, number>; last_24h: Record<string, number>; paused: boolean; stopped: boolean }
export type Schedule = { id: number; key: string; title_en: string; title_th: string; job_kind: string; cron: string; enabled: boolean; catch_up: boolean; last_fired_at: string | null; next_run_at: string | null }
export type Approval = { id: number; kind: string; title: Bi; payload: Record<string, unknown>; risk: string; status: string; requested_by: string; expires_at: string; decided_at: string | null; note: string; created_at: string }
export type Alert = { id: number; code: string; severity: string; title: Bi; detail: string; count: number; last_seen_at: string }
export type System = {
  version: string; python: string; platform: string; started_at: string; cpu_pct: number; ram_pct: number; ram_total_gb: number; disk_free_gb: number; disk_total_gb: number; process_ram_mb: number
  limits: { cpu_pct: number; ram_pct: number; workers: number }; throttled: boolean; threads_alive: number; threads_total: number; database_mb: number; media_mb: number; data_dir: string; inbox_dir: string; outbox_dir: string
  ffmpeg: { ffmpeg: boolean; encoder: string | null; gpu: boolean; ass: boolean }; local_ai: boolean; secret_store: string; samples: { at: string; cpu_pct: number; ram_pct: number }[]
}
export type Settings = {
  backup_keep: number; brand_name: string; engine_autonomy: boolean; hourly_cost: number; log_keep_days: number; radar_keywords: string[]; revenue_targets: number[]; seller_details: string; spend_limit_month: number; tmp_keep_days: number
  external_commands: Record<string, string[]>; spent_this_month: number; secret_store: string; redirect_uri: string; oauth: { platform: string; configured: boolean; client_id: string }[]
}
