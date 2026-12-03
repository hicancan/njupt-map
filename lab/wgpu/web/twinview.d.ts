export type EntityId = string;
export type LngLat = readonly [longitude: number, latitude: number];
export type LngLatHeight = readonly [longitude: number, latitude: number, heightM: number];

export interface Camera {
  /** WGS84 [lng, lat] in degrees, centered on the packed terrain/water at this location. */
  center: LngLat;
  /** Continuous MapLibre Mercator zoom (512 CSS px at zoom zero). */
  zoom: number;
  /** Degrees clockwise from true north; 90 puts east at the top. */
  bearing: number;
  /** Pitch in degrees: 0 looks down, supported range 0..85. */
  pitch: number;
  /** Persistent optical inset, in CSS pixels. Omitted when every edge is 0. */
  padding?: CameraPadding;
}
export interface CameraPadding {
  top: number;
  right: number;
  bottom: number;
  left: number;
}
export interface CameraLimits {
  minZoom: number;
  maxZoom: number;
  minPitch: number;
  maxPitch: number;
}
export type PaddingOptions = number | Partial<CameraPadding>;
export type CameraUpdate = Omit<Partial<Camera>, 'padding'> & {padding?: PaddingOptions};
export type CameraAnimation = CameraUpdate & {
  /** Milliseconds. 0 jumps. Default 500 for easeTo, path-dependent for flyTo. */
  duration?: number;
  /** Positive flyTo zoom curve, default 1.42. Larger values fly wider. */
  curve?: number;
  /** When true, animate even if prefers-reduced-motion is enabled. */
  essential?: boolean;
};
export interface CameraBoundsOptions {
  /** Additional CSS-pixel margins used only for fitting, not persisted. */
  padding?: PaddingOptions;
  bearing?: number;
  pitch?: number;
  maxZoom?: number;
}
export type CameraBounds = readonly [southwest: LngLat, northeast: LngLat];
export interface CameraMovement<T extends 'move' | 'moveend'> {
  type: T;
  camera: Camera;
}
export interface CameraClick {
  type: 'click';
  /** CSS pixels from the canvas's top-left. */
  point: {x: number; y: number};
  /** First terrain/water hit in the presented view; null for sky/outside coverage. */
  lngLat: LngLatHeight | null;
  originalEvent: PointerEvent;
}
export interface CameraEvents {
  move: CameraMovement<'move'>;
  moveend: CameraMovement<'moveend'>;
  click: CameraClick;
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
  /** Initial camera, applied before the eager first frame. */
  camera?: CameraUpdate;
  /** Partial camera limits. Defaults: zoom -2..28, pitch 0..85. */
  cameraLimits?: Partial<CameraLimits>;
  /** Install pointer, wheel, keyboard input. Default true; false leaves input to the caller. */
  interactive?: boolean;
}

export interface Twinview {
  readonly scene: Readonly<{
    buildings: readonly EntityId[];
    rooms: readonly EntityId[];
    origin: readonly [easting: number, northing: number];
  }>;
  /** Replace the current camera synchronously. This schedules no animation or fetch. */
  setCamera(camera: Camera): void;
  getCamera(): Camera;
  /** Update only the supplied fields. Padding is persistent; pass 0 to reset. */
  jumpTo(camera: CameraUpdate): void;
  easeTo(camera: CameraAnimation): void;
  flyTo(camera: CameraAnimation): void;
  /** End animation and inertia at the current view and emit moveend once if moving. */
  stop(): void;
  /** Compute, but do not apply, a camera that fits the terrain inside the bounds. */
  cameraForBounds(bounds: CameraBounds, options?: CameraBoundsOptions): Camera | null;
  getCenter(): LngLat;
  getZoom(): number;
  getBearing(): number;
  getPitch(): number;
  getMinZoom(): number;
  getMaxZoom(): number;
  getMinPitch(): number;
  getMaxPitch(): number;
  setMinZoom(value: number): void;
  setMaxZoom(value: number): void;
  setMinPitch(value: number): void;
  setMaxPitch(value: number): void;
  /** Rotate and tilt by degrees, respecting the current bearing and pitch limits. */
  steer(turn: number, lean: number): void;
  /** Update viewport measurements immediately, in addition to automatic resize. */
  resize(): void;
  on<T extends keyof CameraEvents>(type: T, callback: (event: CameraEvents[T]) => void): () => void;
  off<T extends keyof CameraEvents>(type: T, callback: (event: CameraEvents[T]) => void): void;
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
  /** Latest camera, CSS pixels. Three-tuple height is metres relative to campus datum;
   * with two coordinates use the terrain/water height (null outside its coverage). */
  project(point: LngLatHeight | LngLat): ProjectedPoint | null;
  /** First terrain/water hit, or a fixed campus-local height plane when supplied.
   * Coordinates are CSS pixels; sky, clipping, and uncovered areas return null. */
  unproject(x: number, y: number, heightM?: number): LngLatHeight | null;
  /** Packed terrain/water elevation in metres relative to campus datum, or null outside coverage. */
  groundHeight(point: LngLat): number | null;
  /** Animation-frame cadence, including streaming; returns an unsubscribe function. */
  onFrame(callback: (stats: FrameStats) => void): () => void;
  /** Stop frames/requests and free the native viewer. An existing canvas context remains. */
  dispose(): void;
}

/** Requires a dedicated HTMLCanvasElement with no pre-existing rendering context. */
export function attach(canvas: HTMLCanvasElement, options: AttachOptions): Promise<Twinview>;
