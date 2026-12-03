export type EntityId = string;
export type LngLat = readonly [longitude: number, latitude: number];
export type LngLatHeight = readonly [longitude: number, latitude: number, heightM: number];

export interface Camera {
  /** WGS84 [lng, lat] in degrees, centered on the sea-level ground plane (z=0). */
  center: LngLat;
  /** Continuous MapLibre Mercator zoom (512 CSS px at zoom zero). */
  zoom: number;
  /** Degrees clockwise from true north; 90 puts east at the top. */
  bearing: number;
  /** MapLibre pitch in degrees: 0 looks down, supported range 0..85. */
  pitch: number;
}

export type RoomState = 'lit' | 'free' | 'busy';
export type Appearance = 'auto' | 'light' | 'dark';
export interface PickResult {
  building: EntityId | null;
  /** Only when the visible mesh hit has an authored room binding. */
  room: EntityId | null;
}
export interface ProjectedPoint {
  x: number;
  y: number;
  /** Depth along the viewing axis, in the scene's metre frame. */
  depthM: number;
}
export interface FrameStats {
  readonly fps: number | null;
  readonly p95FrameMs: number | null;
  readonly sampleFrames: number;
  readonly backend: 'WebGPU' | 'WebGL2';
  readonly adapter: string;
  readonly variant: 'webgpu-only' | 'dual';
  readonly chunksLoaded: number;
  readonly chunksTotal: number;
  readonly packMode: 'range' | 'full';
  readonly packRequests: number;
  /** Decoded manifest and delivered pack bytes, not wire bytes. */
  readonly sceneBytes: number;
  readonly firstFrameMs: number;
  readonly firstDetailMs: number | null;
  readonly viewportCss: readonly [width: number, height: number];
  readonly renderSize: readonly [width: number, height: number];
  readonly sceneTime: string;
  readonly error: string | null;
}

export interface AttachOptions {
  manifestUrl: string | URL;
  packUrl: string | URL;
  /** Default false. Make only the rendered background transparent, not geometry or reflections. */
  transparentSky?: boolean;
}

export interface CampusRenderer {
  readonly scene: Readonly<{
    buildings: readonly EntityId[];
    rooms: readonly EntityId[];
    origin: readonly [easting: number, northing: number];
  }>;
  /** Replace the current camera synchronously. This schedules no animation or fetch. */
  setCamera(camera: Camera): void;
  getCamera(): Camera;
  setTime(time: Date): void;
  /** Replace all room states. Unknown ID strings are ignored; unlisted rooms are unlit. */
  setRoomStates(states: ReadonlyMap<EntityId, RoomState>): void;
  /** Replace hidden canonical building IDs. Pass [] to show all. Unknown/room IDs are ignored. */
  setHidden(ids: readonly EntityId[]): void;
  /** Default auto uses the supplied time; light and dark force fixed day/night lighting. */
  setAppearance(mode: Appearance): void;
  /** Building height multiplier in [0,1] relative to each base. Default 1. */
  setFlatten(scale: number): void;
  /** Blend building shading toward local ground, up to 72% at amount 1. Default 0. */
  setFade(amount: number): void;
  /** Null clears. A noncanonical/unknown ID returns false without changing selection. */
  setHighlight(buildingOrRoom: EntityId | null): boolean;
  /** CSS pixels from the top-left of the caller's canvas, on the last presented view. */
  pick(x: number, y: number): PickResult;
  /** Same CSS-pixel space, for the latest set camera; null when behind the near plane. */
  project(point: LngLatHeight): ProjectedPoint | null;
  /** Animation-frame cadence, including streaming; returns an unsubscribe function. */
  onFrame(callback: (stats: FrameStats) => void): () => void;
  /** Stop frames/requests and free the native viewer. An existing canvas context remains. */
  dispose(): void;
}

/** Requires a dedicated HTMLCanvasElement with no pre-existing rendering context. */
export function attach(canvas: HTMLCanvasElement, options: AttachOptions): Promise<CampusRenderer>;
