import type {
  AppStateResponse,
  CameraConfig,
  DetectionEvent,
  EventStatsResponse,
  FaceProfile,
  SystemStatsResponse,
  User,
} from "./types";

export function getStreamUrl(camId: string): string {
  if (typeof window === "undefined") return `/video_feed/${camId}`;
  const port = process.env.NEXT_PUBLIC_BACKEND_PORT || "8090";
  return `${window.location.protocol}//${window.location.hostname}:${port}/video_feed/${camId}`;
}

async function req<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    ...init,
    credentials: "include",
    headers: {
      ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...(init?.headers || {}),
    },
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const err = await res.json();
      detail = err.detail || detail;
    } catch {
      /* ignore */
    }
    throw new Error(detail);
  }
  return res.json();
}

export const api = {
  // Auth
  login: (username: string, password: string) =>
    req<{ status: string; user: User; token: string }>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    }),
  logout: () => req<{ status: string }>("/api/auth/logout", { method: "POST" }),
  me: () => req<{ user: User }>("/api/auth/me"),

  // Users (Admin)
  listUsers: () => req<{ users: User[] }>("/api/users"),
  createUser: (payload: { username: string; full_name: string; role: string; password: string }) =>
    req<{ status: string; user: User }>("/api/users", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateUser: (id: number, payload: { full_name?: string; role?: string; active?: boolean; password?: string }) =>
    req<{ status: string; user: User }>(`/api/users/${id}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  deleteUser: (id: number) => req<{ status: string }>(`/api/users/${id}`, { method: "DELETE" }),

  // Live State & Settings
  getState: () => req<AppStateResponse>("/api/state"),
  updateSettings: (confidence_threshold: number, world_confidence?: number) =>
    req<{ status: string }>("/api/settings", {
      method: "POST",
      body: JSON.stringify({ confidence_threshold, world_confidence }),
    }),

  // Cameras & ROI & Playback
  addCamera: (payload: Partial<CameraConfig> & { name: string; rtsp_url: string }) =>
    req<{ status: string; camera: CameraConfig }>("/api/cameras", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateCamera: (id: string, payload: Partial<CameraConfig>) =>
    req<{ status: string; camera: CameraConfig }>(`/api/cameras/${id}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  toggleCamera: (id: string) => req<{ status: string; enabled: boolean }>(`/api/cameras/${id}/toggle`, { method: "POST" }),
  deleteCamera: (id: string) => req<{ status: string }>(`/api/cameras/${id}`, { method: "DELETE" }),
  uploadVideo: (file: File, name = "", aiModules: string[] = ["anpr"], aiOptions: Record<string, unknown> = {}) => {
    const fd = new FormData();
    fd.append("name", name);
    fd.append("ai_modules", JSON.stringify(aiModules));
    fd.append("ai_options", JSON.stringify(aiOptions));
    fd.append("file", file);
    return req<{ status: string; camera: CameraConfig }>("/api/cameras/upload_video", {
      method: "POST",
      body: fd,
    });
  },
  addRoi: (camId: string, name: string, points: number[][]) =>
    req<{ status: string }>(`/api/cameras/${camId}/rois`, {
      method: "POST",
      body: JSON.stringify({ name, points }),
    }),
  deleteRoi: (camId: string, roiId: string) =>
    req<{ status: string }>(`/api/cameras/${camId}/rois/${roiId}`, { method: "DELETE" }),
  clearRois: (camId: string) =>
    req<{ status: string }>(`/api/cameras/${camId}/rois`, { method: "DELETE" }),
  playbackAction: (camId: string, action: string, value = 0) =>
    req<{ status: string }>(`/api/cameras/${camId}/playback`, {
      method: "POST",
      body: JSON.stringify({ action, value }),
    }),
  resetInOut: (camId: string) =>
    req<{ status: string }>(`/api/cameras/${camId}/reset_in_out`, { method: "POST" }),

  // Events / Detections
  listEvents: (params: Record<string, string | number>) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== "" && v !== undefined && v !== null) qs.set(k, String(v));
    });
    return req<{ items: DetectionEvent[]; total: number }>(`/api/events?${qs.toString()}`);
  },
  getEventStats: () => req<EventStatsResponse>("/api/events/stats"),
  updateEventStatus: (id: number, status: "new" | "verified" | "false_positive") =>
    req<{ status: string }>(`/api/events/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    }),
  deleteEvent: (id: number) => req<{ status: string }>(`/api/events/${id}`, { method: "DELETE" }),
  clearDetections: () => req<{ status: string }>("/api/detections/clear", { method: "POST" }),

  // Faces
  listFaces: () => req<{ faces: FaceProfile[] }>("/api/faces"),
  enrollFace: (name: string, files: File[]) => {
    const fd = new FormData();
    fd.append("name", name);
    files.forEach((f) => fd.append("files", f));
    return req<{ status: string }>("/api/faces", { method: "POST", body: fd });
  },
  autoEnrollFaces: (names: string[], samples_per_person = 4) =>
    req<{ status: string; results: { name: string; enrolled_count: number; candidates_checked: number; skipped: number }[] }>(
      "/api/faces/auto_enroll",
      {
        method: "POST",
        body: JSON.stringify({ names, samples_per_person }),
      }
    ),
  autoEnrollCategory: (query: string, max_people = 20, samples_per_person = 2) =>
    req<{ status: string; people: string[]; total: number }>("/api/faces/auto_enroll_category", {
      method: "POST",
      body: JSON.stringify({ query, max_people, samples_per_person }),
    }),
  stopCategoryEnroll: () =>
    req<{ status: string }>("/api/faces/auto_enroll_stop", { method: "POST" }),
  getEnrollStatus: () =>
    req<{ running: boolean; query: string; done: number; total: number; current: string; enrolled_total: number }>(
      "/api/faces/enroll_status"
    ),
  renameFace: (faceId: string, name: string) =>
    req<{ status: string }>(`/api/faces/${faceId}`, {
      method: "PATCH",
      body: JSON.stringify({ name }),
    }),
  deletePerson: (personName: string) =>
    req<{ status: string; removed: number }>(`/api/faces/person/${encodeURIComponent(personName)}`, { method: "DELETE" }),
  deleteFace: (faceId: string) => req<{ status: string }>(`/api/faces/${faceId}`, { method: "DELETE" }),

  // System
  getSystemStats: () => req<SystemStatsResponse>("/api/system/stats"),
  runCleanup: (days: number) =>
    req<{ status: string; removed_events: number; retention_days: number }>("/api/system/cleanup", {
      method: "POST",
      body: JSON.stringify({ days }),
    }),
};
