#ifndef TWINVIEW_NATIVE_H
#define TWINVIEW_NATIVE_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct TwinviewNativeSession TwinviewNativeSession;

typedef struct {
    uint64_t frames;
    uint64_t triangles;
    uint32_t chunks;
    uint32_t draws;
} TwinviewNativeFrameStats;

typedef struct {
    float position[3];
    float quaternion[4];
    float fov_v_deg;
} TwinviewNativeView;

uint32_t twinview_native_abi_version(void);

/* Pass ISwapChainPanelNative, not the panel's IInspectable. The caller may
   release its reference after create. Data is copied; the two inputs must be
   the matching manifest and v2 pack. The panel thread owns the returned
   session and must destroy it before the panel is abandoned. */
TwinviewNativeSession *twinview_native_create(
    void *panel_native, const uint8_t *manifest, size_t manifest_len,
    const uint8_t *pack, size_t pack_len,
    uint32_t width, uint32_t height, float scale_x, float scale_y,
    const TwinviewNativeView *view, const uint8_t *iso8601, size_t iso8601_len);

/* Session operations run on the same UI thread as create. Status: zero is
   success, negative is failure. Present returns one for a submitted frame
   and zero for a recoverable timeout or changed surface. */
int32_t twinview_native_destroy(TwinviewNativeSession *);
int32_t twinview_native_resize(TwinviewNativeSession *, uint32_t width, uint32_t height, float scale_x, float scale_y);
int32_t twinview_native_present(TwinviewNativeSession *);
int32_t twinview_native_set_view(TwinviewNativeSession *, const TwinviewNativeView *);
int32_t twinview_native_set_time(TwinviewNativeSession *, const uint8_t *iso8601, size_t length);
int32_t twinview_native_set_lights(TwinviewNativeSession *, const uint32_t *room_indices, size_t count);
/* Normalized screen position, top-left origin. UINT32_MAX means no building. */
int32_t twinview_native_pick(TwinviewNativeSession *, float x, float y, uint32_t *building);
int32_t twinview_native_stats(TwinviewNativeSession *, TwinviewNativeFrameStats *);

/* UTF-8, NUL-terminated. A null destination queries the required capacity. */
size_t twinview_native_adapter(TwinviewNativeSession *, uint8_t *out, size_t capacity);
size_t twinview_native_last_error(uint8_t *out, size_t capacity);

#ifdef __cplusplus
}
#endif
#endif
