export type UserRole = "admin" | "operator" | "viewer";

export interface User {
  id: number;
  username: string;
  full_name: string;
  role: UserRole;
  active: number | boolean;
  created_at: string;
  last_login?: string | null;
}

export interface ROIZone {
  id: string;
  name: string;
  points: number[][];
}

export interface AIOptions {
  ppe_classes?: string[];
  ppe_rules?: Record<string, "both" | "without" | "with" | "off">;
  ppe_violations_only?: boolean;
  object_classes?: string[];
  count_classes?: string[];
  traffic_rules?: string[];
  traffic_direction?: "up" | "down" | "left" | "right";
  traffic_anpr?: boolean;
  parking_rules?: string[];
  parking_dwell_sec?: number;
  parking_anpr?: boolean;
  intrusion_targets?: string[];
  in_out_classes?: string[];
  in_out_record?: boolean;
  fr_threshold?: number;
}

export interface CameraConfig {
  id: string;
  name: string;
  rtsp_url: string;
  enabled: boolean;
  ai_modules: string[];
  ai_options?: AIOptions;
  rois?: ROIZone[];
}

export interface DetectionEvent {
  id?: number;
  ai_type: string;
  alert_level: "info" | "warning" | "critical";
  text: string;
  conf: number;
  time: string;
  camera_id: string;
  camera: string;
  zone: string;
  plate_url: string;
  vehicle_url: string;
  video_url: string;
  status?: "new" | "verified" | "false_positive";
}

export interface LiveCounts {
  people?: number;
  vehicles?: number;
  cars?: number;
  bikes?: number;
  scooties?: number;
  autos?: number;
  e_rickshaws?: number;
  buses?: number;
  trucks?: number;
  bicycles?: number;
}

export interface InOutCounts {
  in_people?: number;
  out_people?: number;
  in_vehicles?: number;
  out_vehicles?: number;
  net_people?: number;
  net_vehicles?: number;
}

export interface PlaybackState {
  is_vod: boolean;
  paused: boolean;
  position: number;
  duration: number;
}

export interface AppStateResponse {
  config: {
    confidence_threshold: number;
    world_confidence?: number;
    retention_days?: number;
    cameras: CameraConfig[];
  };
  detections: DetectionEvent[];
  active_workers: string[];
  live_counts: Record<string, LiveCounts>;
  in_out_counts: Record<string, InOutCounts>;
  playback: Record<string, PlaybackState>;
}

export interface EventStatsResponse {
  total_all: number;
  total_today: number;
  critical_today: number;
  by_ai: { ai_type: string; count: number }[];
  hourly: { hour: string; count: number }[];
}

export interface SystemStatsResponse {
  gpu: {
    name: string;
    vram_used_mb: number;
    vram_total_mb: number;
    gpu_util_pct: number;
    temp_c: number;
  } | null;
  ram: { total_mb: number; used_mb: number };
  cpu_cores: number;
  disk_total_gb: number;
  disk_used_gb: number;
  disk_free_gb: number;
  active_workers: number;
  total_cameras: number;
  retention_days: number;
}

export interface FaceProfile {
  name: string;
  filename: string;
  image_url: string;
}

export const AI_MODULES: { id: string; label: string; desc: string; color: string }[] = [
  { id: "anpr", label: "ANPR (Plates)", desc: "Cars, Bikes, Scooty, Auto & E-Rickshaw plates", color: "#059669" },
  { id: "ppe", label: "PPE Safety", desc: "Helmet, Jacket, Gloves, Shoes & Mask", color: "#0d9488" },
  { id: "object", label: "Object Detection", desc: "80+ COCO + Custom Objects (YOLO-World)", color: "#d97706" },
  { id: "fr", label: "Face Recognition", desc: "Multi-face detection & gallery matching", color: "#7c3aed" },
  { id: "count", label: "People & Vehicle Count", desc: "Live breakdown incl. Auto, E-Rickshaw, Scooty", color: "#16a34a" },
  { id: "fire", label: "Fire & Smoke", desc: "Flame-core & smoke plume alerts", color: "#ea580c" },
  { id: "weapon", label: "Weapon Detection", desc: "Global firearms, blades, explosives & drones", color: "#dc2626" },
  { id: "emotion", label: "Emotion / Mood", desc: "Happy, Sad, Angry, Fear, Surprise, Neutral", color: "#db2777" },
  { id: "behavior", label: "Behavior / Fight", desc: "Group fight instigator & suspicious motion", color: "#d97706" },
  { id: "traffic", label: "Traffic + ANPR", desc: "Wrong-way & illegal overtake + plate capture", color: "#e11d48" },
  { id: "parking", label: "Parking + ANPR", desc: "No-parking dwell & multi-slot straddling", color: "#ca8a04" },
  { id: "intrusion", label: "Laser Fence", desc: "Multi-ROI virtual intrusion alerts", color: "#be123c" },
  { id: "in_out", label: "IN / OUT Counter", desc: "2-Lane directional crossing counter", color: "#0f766e" },
];

export const COUNT_VEHICLES = [
  { id: "person", label: "Person" },
  { id: "car", label: "Car / SUV" },
  { id: "motorcycle", label: "Bike / Motorcycle" },
  { id: "scooty", label: "Scooty" },
  { id: "auto_rickshaw", label: "Auto-Rickshaw" },
  { id: "e_rickshaw", label: "E-Rickshaw" },
  { id: "bus", label: "Bus" },
  { id: "truck", label: "Truck" },
  { id: "bicycle", label: "Bicycle" },
];

export const COCO_80_CLASSES = [
  "person", "bicycle", "car", "motorcycle", "airplane", "bus", "train", "truck", "boat",
  "traffic light", "fire hydrant", "stop sign", "parking meter", "bench", "bird", "cat",
  "dog", "horse", "sheep", "cow", "elephant", "bear", "zebra", "giraffe", "backpack",
  "umbrella", "handbag", "tie", "suitcase", "frisbee", "skis", "snowboard", "sports ball",
  "kite", "baseball bat", "baseball glove", "skateboard", "surfboard", "tennis racket",
  "bottle", "wine glass", "cup", "fork", "knife", "spoon", "bowl", "banana", "apple",
  "sandwich", "orange", "broccoli", "carrot", "hot dog", "pizza", "donut", "cake",
  "chair", "couch", "potted plant", "bed", "dining table", "toilet", "tv", "laptop",
  "mouse", "remote", "keyboard", "cell phone", "microwave", "oven", "toaster", "sink",
  "refrigerator", "book", "clock", "vase", "scissors", "teddy bear", "hair drier", "toothbrush",
];

export const CUSTOM_EXTRA_OBJECTS = [
  "dustbin", "scooter", "scooty", "auto rickshaw", "e-rickshaw",
  "bag", "luggage", "camera", "fridge", "crate", "stand",
];
