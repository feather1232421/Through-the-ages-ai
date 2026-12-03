import type { CivilCardCatalog, LegalAction, MatchView, MilitaryCatalog } from './types'

export type SessionStart = MatchView & { seat_token?: string }
export interface ReplayView {
  replay_id: string
  step: number
  total_steps: number
  view: MatchView
}

let seatToken: string | null = null
export function setSeatToken(token: string | null) { seatToken = token }
let accountToken: string | null = null
export function setAccountToken(token: string | null) { accountToken = token }

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message)
  }
}

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...(seatToken ? { Authorization: `Bearer ${seatToken}` } : {}), ...init?.headers },
  })
  if (!response.ok) {
    let message = `${response.status} ${response.statusText}`
    try {
      const body = await response.json() as { detail?: string }
      if (body.detail) message = body.detail
    } catch {
      // Keep the HTTP status when a proxy or server returns non-JSON.
    }
    throw new ApiError(message, response.status)
  }
  if (response.status === 204) return null as T
  return response.json() as Promise<T>
}

export interface ModelCatalog {
  models: Array<{ id: string; title: string }>
  supports_models: boolean
  can_open_folder: boolean
}
export function getModels() { return request<ModelCatalog>('/api/models') }
export function openModelsFolder() {
  return request<null>('/api/models/open-folder', {
    method: 'POST', headers: { 'X-TTA-Open-Folder': '1' },
  })
}

export function createMatch(playerCount: number, seats: string[], seed: number,
  playMode: 'hotseat' | 'seated', seatKey?: string) {
  return request<SessionStart>('/api/matches', {
    method: 'POST',
    body: JSON.stringify({ player_count: playerCount, seats, seed, play_mode: playMode, seat_key: seatKey || undefined }),
  })
}

export function joinMatch(matchId: string, playerId: number, seatKey?: string) {
  return request<SessionStart>(`/api/matches/${matchId}/join`, {
    method: 'POST', body: JSON.stringify({ player_id: playerId, seat_key: seatKey || undefined }),
  })
}

export function getMatch(matchId: string, sinceRevision?: number) {
  const suffix = sinceRevision === undefined ? '' : `?since_revision=${sinceRevision}`
  return request<MatchView | null>(`/api/matches/${matchId}${suffix}`)
}

export function getMatchRecord(matchId: string, hideNames = false) {
  return request<{ jsonl: string }>(`/api/matches/${matchId}/record${hideNames ? '?hide_names=true' : ''}`)
}

export function importReplay(jsonl: string, viewerId = 0) {
  return request<ReplayView>('/api/replays', {
    method: 'POST', body: JSON.stringify({ jsonl, viewer_id: viewerId }),
  })
}

export function getReplayStep(replayId: string, step: number, viewerId: number) {
  return request<ReplayView>(`/api/replays/${replayId}?step=${step}&viewer_id=${viewerId}`)
}

export function closeReplay(replayId: string) {
  return request<null>(`/api/replays/${replayId}`, { method: 'DELETE' })
}

export function getReplayCivilCardCatalog(replayId: string, step: number, viewerId: number) {
  return request<CivilCardCatalog>(
    `/api/replays/${replayId}/civil-card-catalog?step=${step}&viewer_id=${viewerId}`,
  )
}

export function getMilitaryCatalog(playerCount: number) {
  return request<MilitaryCatalog>(`/api/cards/military/catalog?player_count=${playerCount}`)
}

export function getCivilCardCatalog(matchId: string) {
  return request<CivilCardCatalog>(`/api/matches/${matchId}/civil-card-catalog`)
}

export function submitAction(matchId: string, playerId: number, action: LegalAction) {
  return request<MatchView>(`/api/matches/${matchId}/actions`, {
    method: 'POST',
    body: JSON.stringify({ player_id: playerId, action }),
  })
}

export function undo(matchId: string, playerId: number) {
  return request<MatchView>(`/api/matches/${matchId}/undo`, {
    method: 'POST',
    body: JSON.stringify({ player_id: playerId }),
  })
}

export interface AccountSession { user_id: number; username: string; token: string }
export interface LobbyRoom {
  number: number
  status: 'empty' | 'waiting' | 'countdown' | 'running' | 'finished'
  player_count: number
  ai_count: number
  ai_names: string[]
  host_id: number | null
  members: Array<{ user_id: number; username: string; ready: boolean }>
  countdown_until: number | null
  match_id: string | null
  seat_token: string | null
  player_id: number | null
}
export interface LobbyView {
  user_id: number
  username: string
  online: Array<{ id: number; username: string }>
  rooms: LobbyRoom[]
}

async function accountRequest<T>(url: string, init?: RequestInit): Promise<T> {
  return request<T>(url, {
    ...init,
    headers: { ...(accountToken ? { Authorization: `Bearer ${accountToken}` } : {}), ...init?.headers },
  })
}

export function registerAccount(username: string, password: string) {
  return accountRequest<AccountSession>('/api/accounts/register', {
    method: 'POST', body: JSON.stringify({ username, password }),
  })
}
export function loginAccount(username: string, password: string) {
  return accountRequest<AccountSession>('/api/accounts/login', {
    method: 'POST', body: JSON.stringify({ username, password }),
  })
}
export function logoutAccount() {
  return accountRequest<{ ok: boolean }>('/api/accounts/logout', { method: 'POST' })
}
export function getLobby() { return accountRequest<LobbyView>('/api/lobby') }
export function enterLobbyRoom(number: number, password: string, playerCount: number, aiSeats: string[]) {
  return accountRequest<LobbyRoom>(`/api/rooms/${number}/enter`, {
    method: 'POST', body: JSON.stringify({ password, player_count: playerCount, ai_count: aiSeats.length, ai_seats: aiSeats }),
  })
}
export function readyLobbyRoom(number: number, ready: boolean) {
  return accountRequest<LobbyRoom>(`/api/rooms/${number}/ready`, {
    method: 'POST', body: JSON.stringify({ ready }),
  })
}
export function leaveLobbyRoom(number: number) {
  return accountRequest<{ ok: boolean }>(`/api/rooms/${number}/leave`, { method: 'POST' })
}
