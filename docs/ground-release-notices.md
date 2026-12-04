# Ground data credits for a public map

Distribute the notices with the data as well as presenting them to people viewing the map. The [Copernicus collection](https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM) specifies the **modified** GLO-30 credit; the [GLO-30-F licence, article 6(b)–(e)](https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/DEM/resources/license/License-COPDEM-30.pdf) also requires a liability notice, prohibits implying endorsement, and passes these obligations to redistributors. The two required sentences are recorded under [elevation source notices](../bindings/terrain/README.md#来源声明); they are emitted without abbreviating the agencies or substituting “Copernicus” alone. A third party’s photo, video or map appearing in a research citation acquires **no** redistribution rights from these licences.

| Source | What travels in the actual release |
|---|---|
| Adapted elevation | The twin manifest’s `regional_terrain.source` contains the full `attribution`, mandatory liability `notice`, `license` PDF, official `collection`, `doi`, and raw tile source IDs/hashes. `vertical_datum.attribution` and `.notice` agree. Do not strip these from offline/cached exports. |
| Roads, mapped features, and the OSM-derived spatial database | The same manifest’s `regional_terrain.visibility` carries `osm_attribution`, `osm_copyright`, and the direct `osm_license` URL. The outer release manifest’s `source_notices` also links both notices and points to the editable `map/layers/` shipped in the release archive. Keep the derived OSM database available under [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/) and distinguish it from the separate rights for elevation, code and original visual works in [LICENSES.md](../LICENSES.md). |
| Public renders and interactive maps | Attribute © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). For a release of screenshots/film retain readable credit by or with the viewing material, not just in source control. See [OSMF attribution guidance for interactive maps and static media](https://osmfoundation.org/wiki/Licence/Attribution_Guidelines). No project or depiction implies endorsement by any source. |

## Release check and client handoff

1. From the **matching** source revision, audit the actual bytes that will be served. For an unpacked njupt-map release:

   ```sh
   python -m src.map.release_notices 'STAGE/space/仙林/twin/manifest.json' --release-manifest STAGE/manifest.json
   ```

   For a client data stage supply the actual twin `manifest.json` referenced by that stage’s versioned map entry as the positional argument, not the author index or a screenshot; omit the outer `--release-manifest` when testing only the embedded pair. A product published from this source must pass. `stage_release` also checks mandatory fields before writing the first output. The same geometry can only be credited correctly if the stage preserves its manifest.
2. **Separate owner signoff, not implied by this repository’s CI:** record version, platform, screenshot and opened target on **each** of Web, Android and Windows. Open the released map in a fresh profile and verify a legible © OpenStreetMap contributors credit together with licence access; if a start-up credit collapses, verify legal information remains discoverable and that the copyright/licence links work. Check the complete modified elevation credit and art. 6(c) liability statement are accessible in the map’s attribution / legal notices, including bundled text offline. No new client styling is prescribed. Check public still images/video or redistributed data separately when applicable. Do not sign off on the other two platforms from one client screenshot.
3. Record the published source-data link/archive accessible **without account or payment** for the OSM-derived database; preserve notices when re-exporting. Confirm the clickable URLs identify the material they license rather than applying the ODbL to the Copernicus DSM or the project’s whole source tree.

| Client | Pack notices can be verified here | App-visible screenshot/link check |
|---|---|---|
| Web | Yes | Requires release owner’s verification |
| Android | Yes | Requires release owner’s verification |
| Windows | Yes | Requires release owner’s verification |
