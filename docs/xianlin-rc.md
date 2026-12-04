# Xianlin release candidate inputs

The assembly starts from the published main commit `8b750586f836b19cb1b693770b3b9b294c3e9f6c`. Each branch below is retained as an ancestor of the assembly, rather than copied into a separate dataset.

| Source | Pinned commit |
| --- | --- |
| Regional terrain and shoreline evidence | `0393f640bc478e3ff94594ff71701ef98d14b7b3` |
| Roads and walkway cross sections | `6d409de6f2db761b8575526b6d69871a071bcdd9` |
| Physical plaza/paving ownership | `ea31da15dda5eb1755c8eb112ef515765ffcdb50` |
| Green/water classification and evidence | `5977214aa6b5ec1bae1e22bb00d5acc583bd8331` |
| Terrain-seated library west entrance | `55c38f5e8788e8cabbc5e7f540dad98de082412b` |
| Open south portico across visual detail levels | `14e1d0ba5c032053ab4e51f3c68561fe01931edd` |
| Teaching Building 1 entrance | `c37e0684a2c4ee294a5c741256c348561ed86c49` |
| Teaching Building 2 exterior | `8438c8eb96ed721e6d81a4341f05a5c5c4aa7782` |
| Teaching Building 4 exterior | `0ccc6ea0075d5b3572e27f142301eb3741a0d15e` |
| Library signage from licensed type | `487c7e23972411eaa7a0a7197f4ccffa74a8b63a` |
| Building-default room routing | `78648ffd5fa17dcd0f935312a23cca259754adac` |

Terrain, road, and paving are exact V4 acceptance inputs. Green and entry were not compiled into that earlier isolated V4 pair: these are their last received snapshots before that acceptance build (19:51:56 UTC and 19:41:48 UTC on 2026-12-04). Their eligibility and effect are checked on the assembled data; the old V4 result is not a pass for this pair. The Teaching Building 3 branch and fit follow-up were not accepted for inclusion; the original main building is retained. Separate instrumentation-only branches are not production inputs.

Entrances attach to the authored local grade before extending it, and the entry approach is among the registered footprints protected from regional interpolation and shoreline adjustments. Disputed overlapping wet areas retain unknown height, not a new walkable surface. Source copyrights are listed in [LICENSES](../LICENSES.md). The [package CLI](../src/map/release.py) has a strictly local `--dry-run`. The paired compiler is pinned in pyproject.toml and uv.lock; on a clean clone without a local Git mapping it becomes fetchable after that exact compiler revision is published to the canonical repository.
