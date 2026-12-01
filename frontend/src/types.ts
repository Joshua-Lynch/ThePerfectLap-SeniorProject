// Shapes of the JSON written by `python -m perfectlap.export` (backend/src/perfectlap/export.py)
// and served by the API (backend/src/perfectlap/analysis.py).

export interface XY {
  x: number[];
  y: number[];
}

export interface TrackInfo {
  slug: string;
  year: number;
  round: number;
  event_name: string;
  circuit: string;
  country: string;
  locality: string;
}

export interface TrackCard extends TrackInfo {
  driver: string;
  driver_name: string;
  team: string;
  team_color: string;
  lap_time: number;
  simulated_lap_time: number;
  length_m: number;
  corner_count: number;
  rotation_deg: number;
  outline: XY;
}

export interface DataIndex {
  default_season: number;
  seasons: Record<string, TrackCard[]>;
}

export interface LapSummary {
  lap_time: number;
  sectors: [number, number, number];
}

export interface Analysis {
  track: TrackInfo;
  reference: LapSummary & {
    driver: string;
    driver_name: string;
    team: string;
    team_color: string;
  };
  simulated: LapSummary & { model: string; description: string };
  geometry: {
    length_m: number;
    width_m: number;
    rotation_deg: number;
    sector_boundaries_m: [number, number];
    center: XY;
    left: XY;
    right: XY;
    ai_line: XY;
  };
  corners: { label: string; distance_m: number; x: number; y: number }[];
  traces: {
    distance_m: number[];
    human_speed_kmh: number[];
    ai_speed_kmh: number[];
    human_time_s: number[];
    ai_time_s: number[];
    delta_s: number[];
    throttle_pct: number[];
    brake: number[];
    gear: number[];
  };
  corner_gains: { label: string; gain_s: number; start_m: number; end_m: number }[];
  report: {
    headline: string;
    setup: { direction: string; reason: string };
    corners: { label: string; gain_s: number }[];
    model: {
      name: string;
      description: string;
      /** Fitted car for the physics model (empty for the baseline model). */
      parameters: Partial<{
        cornering_g_100kmh: number;
        cornering_g_250kmh: number;
        braking_g_100kmh: number;
        braking_g_250kmh: number;
        traction_g_100kmh: number;
        power_kw: number;
        top_speed_kmh: number;
      }>;
    };
    limitations: string[];
  };
}
