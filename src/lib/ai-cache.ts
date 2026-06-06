/**
 * AI Response Cache — Supabase-backed cache for LLM responses.
 *
 * Uses the existing `ai_cache` table to store and retrieve AI-generated
 * JSON responses, eliminating redundant LLM calls for identical queries.
 *
 * Cache keys are deterministic strings derived from request parameters,
 * e.g. "stays::jaipur::15000::hostel" or "places::goa::landmarks".
 */

import { createClient } from '@supabase/supabase-js'

// Use a lightweight admin-style client (no cookies needed for cache ops)
const supabaseUrl = process.env.NEXT_PUBLIC_SUPABASE_URL!
const supabaseKey = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!

function getSupabase() {
  return createClient(supabaseUrl, supabaseKey)
}

/**
 * Build a normalized, deterministic cache key from parts.
 * All parts are lowercased and trimmed for consistent matching.
 */
export function buildCacheKey(...parts: (string | number | undefined | null)[]): string {
  return parts
    .map((p) => String(p ?? '').toLowerCase().trim().replace(/\s+/g, '-'))
    .join('::')
}

/**
 * Look up a cached AI response by key.
 * Returns the parsed JSON response if found and not expired, or null.
 */
export async function getCachedAIResponse(cacheKey: string): Promise<any | null> {
  try {
    const supabase = getSupabase()
    const { data, error } = await supabase
      .from('ai_cache')
      .select('response, expires_at')
      .eq('cache_key', cacheKey)
      .single()

    if (error || !data) return null

    // Check TTL expiration
    if (data.expires_at) {
      const expiresAt = new Date(data.expires_at)
      if (expiresAt < new Date()) {
        // Expired — delete stale entry asynchronously and return null
        supabase.from('ai_cache').delete().eq('cache_key', cacheKey).then(() => {
          console.log(`[AI-Cache] Expired entry deleted: ${cacheKey}`)
        })
        return null
      }
    }

    console.log(`[AI-Cache] ✅ HIT: ${cacheKey}`)
    return data.response
  } catch (err) {
    console.warn(`[AI-Cache] Read error for ${cacheKey}:`, err)
    return null
  }
}

/**
 * Save an AI response to the cache.
 * Uses upsert so repeated writes for the same key just refresh the data.
 */
export async function setCachedAIResponse(
  cacheKey: string,
  route: string,
  destination: string,
  response: any,
  provider: string,
  ttlDays: number = 7
): Promise<void> {
  try {
    const supabase = getSupabase()
    const expiresAt = new Date()
    expiresAt.setDate(expiresAt.getDate() + ttlDays)

    const { error } = await supabase
      .from('ai_cache')
      .upsert(
        {
          cache_key: cacheKey,
          route,
          destination,
          response,
          provider,
          created_at: new Date().toISOString(),
          expires_at: expiresAt.toISOString(),
        },
        { onConflict: 'cache_key' }
      )

    if (error) {
      console.warn(`[AI-Cache] Write error for ${cacheKey}:`, error.message)
    } else {
      console.log(`[AI-Cache] 💾 SAVED: ${cacheKey} (expires ${expiresAt.toLocaleDateString()})`)
    }
  } catch (err) {
    // Cache write failure is non-critical — log and continue
    console.warn(`[AI-Cache] Write exception for ${cacheKey}:`, err)
  }
}
