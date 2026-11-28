import { httpJson } from "./http";

/** AC-4640 K1: the workspace's Brand voices library. */
export type VoiceProvider = "cartesia" | "elevenlabs" | "heygen";
export type BrandVoice = {
  id: number; provider: VoiceProvider; provider_label: string; voice_id: string; name: string; description: string;
  language: string; speed: number; emotion: string; role: string; role_label: string;
};
export type BrandVoiceLibrary = {
  voices: BrandVoice[];
  roles: { id: string; label: string }[];
  providers: { id: VoiceProvider; label: string; connected: boolean }[];
  emotions: string[];
  film_provider: VoiceProvider;
  /** Providers films can speak with (a film role takes a voice from one of them). */
  film_providers?: VoiceProvider[];
  max: number;
  has_narrator: boolean;
  can_edit: boolean;
};
export type ProviderVoice = { voice_id: string; name: string; description: string; language: string; gender: string; own: boolean; has_preview: boolean };
export type VoiceEdit = Partial<Pick<BrandVoice, "name" | "description" | "language" | "speed" | "emotion" | "role">>;

const json = (body: unknown): RequestInit => ({ headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

export const brandVoicesApi = {
  library: () => httpJson<BrandVoiceLibrary>("/api/brand-voices", { cache: "no-store" }),
  add: (voice: { provider: VoiceProvider; voice_id: string; name: string; description: string; language: string; role?: string }) =>
    httpJson<BrandVoiceLibrary>("/api/brand-voices", { method: "POST", ...json(voice) }),
  edit: (id: number, patch: VoiceEdit) => httpJson<BrandVoiceLibrary>(`/api/brand-voices/${id}`, { method: "PATCH", ...json(patch) }),
  remove: (id: number) => httpJson<BrandVoiceLibrary>(`/api/brand-voices/${id}`, { method: "DELETE" }),
  browse: (provider: VoiceProvider, filters: { q?: string; gender?: string; cursor?: string }) =>
    httpJson<{ items: ProviderVoice[]; next_cursor: string }>(
      `/api/brand-voices/providers/${provider}/voices?${new URLSearchParams(Object.entries(filters).filter(([, v]) => v) as [string, string][])}`,
      { cache: "no-store" },
    ),
  pronunciation: () => httpJson<Pronunciation>("/api/brand-voices/pronunciation", { cache: "no-store" }),
  savePronunciation: (items: PronunciationItem[]) => httpJson<Pronunciation>("/api/brand-voices/pronunciation", { method: "PUT", ...json({ items }) }),
  pronunciationSampleHref: (text: string) => `/api/brand-voices/pronunciation/sample?${new URLSearchParams({ text })}`,
  cloneCartesia: (form: FormData) => httpJson<BrandVoiceLibrary & { cloned?: { name: string; accent_error?: string } }>("/api/brand-voices/clone/cartesia", { method: "POST", body: form }),
  cloneElevenLabs: (form: FormData) => httpJson<BrandVoiceLibrary & { cloned?: { name: string; requires_verification?: boolean } }>("/api/brand-voices/clone/elevenlabs", { method: "POST", body: form }),
  sampleHref: (provider: VoiceProvider, voiceId: string) => `/api/brand-voices/providers/${provider}/voices/${encodeURIComponent(voiceId)}/sample`,
};

/** AC-4640 K6: word → how to say it. Loop builds the provider's dictionary itself. */
export type PronunciationItem = { text: string; pronunciation: string; case_sensitive: boolean };
export type Pronunciation = { items: PronunciationItem[]; synced: boolean; provider_connected: boolean; max: number };
