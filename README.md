# NerdWorld

NerdWorld is NerdWord's auto-updating iOS source for rootless jailbreak packages, sideloadable apps, and raw dylib tweaks.

**Website:** <https://ttvnerdword.github.io/NerdWorld/>  
**Repository:** <https://github.com/TTVNerdWord/NerdWorld>

![NerdWorld website](assets/screenshot.png)

## Install

Add NerdWorld as a source in the matching client:

| Client | What to add |
| --- | --- |
| **Sileo / Zebra / APT** | `https://raw.githubusercontent.com/TTVNerdWord/NerdWorld/gh-pages/` |
| **SideStore / AltStore / LiveContainer** | `https://raw.githubusercontent.com/TTVNerdWord/NerdWorld/gh-pages/apps.json` |
| **ESign** | `https://raw.githubusercontent.com/TTVNerdWord/NerdWorld/gh-pages/esign.json` |
| **Feather** | `https://raw.githubusercontent.com/TTVNerdWord/NerdWorld/gh-pages/feather.json` |
| **Scarlet** | `https://raw.githubusercontent.com/TTVNerdWord/NerdWorld/gh-pages/scarlet.json` |
| **GBox** | `https://raw.githubusercontent.com/TTVNerdWord/NerdWorld/gh-pages/gbox.json` |
| **LiveContainer raw tweaks** | Open `https://raw.githubusercontent.com/TTVNerdWord/NerdWorld/gh-pages/tweaks.json`, download a `.dylib`, then import it in LiveContainer's Tweaks tab. |

The [website](https://ttvnerdword.github.io/NerdWorld/) shows the current apps, packages, and tweaks with copy buttons for every source URL.

## Contents

| Folder | Holds | Published to |
| --- | --- | --- |
| `ipas/` | Sideloadable apps and their metadata | AltStore-style JSON sources |
| `debs/` | Rootless `.deb` packages | APT index, Sileo, and Zebra |
| `dylibs/` | Raw `.dylib` tweaks | LiveContainer `tweaks.json` |
| `web/` | Static site HTML, CSS, and JavaScript | NerdWorld website |
| `assets/` | Icons, header art, and site images | Website and repository metadata |
| `scripts/build_repo.py` | Builds all generated indexes and package files | `gh-pages` branch |

## How it updates

The [Build and publish NerdWorld](.github/workflows/pages.yml) workflow runs on every push to `main` and can be started manually. It builds the generated repository into `_site` and publishes that folder to the `gh-pages` branch. Edit the source files on `main`, not the generated files on `gh-pages`.

## Development

The build script uses only the Python standard library and `dpkg-deb`.

```powershell
python scripts\build_repo.py --output _site
python tests\test_build_repo.py
```

`--base-url` overrides the public URL from `repo.json`. Use it for local builds that should not point at the live site.
## Why?

A friend saw the release of NetTools and said "Well I dont wanna go to a Github for every update", So, I used a skeleton from a previous project to make my own iOS repo. This lets it auto update tweaks in the package managers, and is overall more organized.

## License

MIT. See [LICENSE](LICENSE).
