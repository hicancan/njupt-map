import { diffuseColor, materialEmissive, texture } from 'three/tsl';

/**
 * Static opaque receivers only. Keep standard glTF AO in R, so even a reader
 * unaware of campusBounce gets a valid occlusion map. Three handles UV1 and
 * KHR_texture_transform. Add the diffuse bounce AFTER AO: Cycles already
 * accounts for occlusion along the reflected path. No direct key or sky term.
 */
export function bindBakedLight(renderer, node, mode) {
  const source = node.material;
  if (source.userData.campusBounce !== 'gba-sqrt-v1') return false;
  if (!node.geometry.hasAttribute('uv1') || source.aoMap?.channel !== 1 ||
      !['', 'srgb-linear'].includes(source.aoMap.colorSpace) || source.transparent) {
    throw new Error('Invalid linear UV1 lightmap on ' + [source.name, source.aoMap?.channel, source.aoMap?.colorSpace, node.geometry.hasAttribute('uv1'), source.transparent].join('/'));
  }
  if (mode === 'off') {
    source.aoMapIntensity = 0;
  } else if (mode === 'on') {
    const material = renderer.library.fromMaterial(source);
    const bounce = texture(source.aoMap).gba;
    // diffuseColor already incorporates the authored base texture and (1-metalness).
    material.emissiveNode = materialEmissive.add(diffuseColor.rgb.mul(bounce.mul(bounce)));
    node.material = material;
  } else if (mode !== 'ao') {
    throw new Error('Invalid bake mode: ' + mode);
  }
  return true;
}
