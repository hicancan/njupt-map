# Licensing and attribution

Licenses apply by material, not simply because a file is in this repository.

| Material | License / attribution |
| --- | --- |
| Original project code | GNU AGPL-3.0-or-later; see [LICENSE](LICENSE) |
| Original modeling, scene composition, documentation, animation and synthesized soundtrack | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), attribution: `hicancan / njupt-map`; subject to the third-party exclusions below |
| OpenStreetMap source data and the derived campus spatial database | [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/); © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) |
| Author elevation controls and terrain geometry derived from Copernicus WorldDEM-30 | [Copernicus GLO-30 license](https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/DEM/resources/license/License-COPDEM-30.pdf); [elevation provenance and notices](bindings/terrain/README.md) |
| Public Xianlin library crown and canopy lettering outlines | Noto Serif CJK SC 2.003, © 2017–2024 Adobe; [SIL OFL 1.1 and notice](bindings/campus-exterior/library/OFL.txt), [source files and geometry method](bindings/campus-exterior/library/README.md). Does not cover the depicted institution’s marks. |
| Poly Haven textures and tree asset | [CC0](https://polyhaven.com/license); individual provenance in the Blender engineering asset manifest |
| Third-party photographs, maps, floorplan photographs, documents, school calligraphy and marks | Their respective rights holders; the original-project licenses do not grant rights to these materials |

Preserve the OpenStreetMap attribution when distributing maps, spatial databases and rendered views based on them. The editable GeoPackage and source attribution are provided alongside the 3D produced works; the visual-asset license does not replace database-license obligations.

The public repository contains observation metadata and sources that have an identified distribution license. Unreviewed third-party image/document originals and restricted evacuation-plan photographs remain in the local observation collection and are excluded from Git. Native Blender files must not embed those restricted originals. Missing optional reference images in a public checkout do not prevent use of the campus geometry.

Names, school marks and calligraphic shapes depicted as part of the modeled campus identify the real institution. They remain third-party material, are excluded from the original visual-asset license, and imply no endorsement by 南京邮电大学. This is an independent campus reconstruction project.

See [observation sources](docs/observations.md) for the source and permissions workflow.

For the machine-readable ground notices, the staged-package audit and the separate Web/Android/Windows display checks, see [ground data release checklist](docs/ground-release-notices.md). A manifest receipt alone does not verify that any of the three applications actually displays the credits.
