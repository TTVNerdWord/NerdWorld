# NerdWorld

My repo ok.

**Repository:** https://github.com/TTVNerdWord/NerdWorld

**Landing page:** https://ttvnerdword.github.io/NerdWorld/

## Add NerdWorld

| Client | What to add |
| --- | --- |
| **Sileo / Zebra / APT** | `https://raw.githubusercontent.com/TTVNerdWord/NerdWorld/gh-pages/` |
| **SideStore / AltStore / LiveContainer** | `https://raw.githubusercontent.com/TTVNerdWord/NerdWorld/gh-pages/apps.json` |
| **ESign** | `https://raw.githubusercontent.com/TTVNerdWord/NerdWorld/gh-pages/esign.json` |
| **Feather** | `https://raw.githubusercontent.com/TTVNerdWord/NerdWorld/gh-pages/feather.json` |
| **Scarlet** | `https://raw.githubusercontent.com/TTVNerdWord/NerdWorld/gh-pages/scarlet.json` |
| **GBox** | `https://raw.githubusercontent.com/TTVNerdWord/NerdWorld/gh-pages/gbox.json` |
| **LiveContainer raw tweaks** | Open `https://raw.githubusercontent.com/TTVNerdWord/NerdWorld/gh-pages/tweaks.json`, download a `.dylib`, then import it in LiveContainer's Tweaks tab. |

The landing page also shows these source URLs with copy buttons. The NerdWorld icon is published as the repository icon for Sileo, Zebra, SideStore, and AltStore-compatible sources.

## Adding apps and tweaks to NerdWorld

Upload the files below to GitHub or commit and push them to `main`. The GitHub
Action rebuilds the site and indexes automatically.

| Folder | Put this there | Result |
| --- | --- | --- |
| `ipas/` | `.ipa` files | Published in the app sources and shown under Apps on the landing page. |
| `debs/` | Finished `.deb` files | Indexed for Sileo/Zebra/APT and shown under Packages. |
| `dylibs/` | `.dylib` files | Offered as raw downloads; a matching filter also builds an installable rootless `.deb`. |

### Apps (`.ipa`)

- Upload each new version as a new filename. Keep the old file too if you want old versions to remain downloadable.
- The site reads the app name, bundle ID, version, build, minimum iOS version, privacy strings, and icon (best effort) from the IPA.
- Optional pretty metadata: place `MyApp.json` beside `MyApp.ipa` with fields such as `name`, `developerName`, `subtitle`, `localizedDescription`, `category`, `tintColor`, and `icon` (an asset path like `assets/my-icon.png`).
- Only upload your own builds or apps you have permission to distribute.

### Packages (`.deb`)

- Any valid Debian package can go in `debs/`; its existing control metadata is used.
- To show a custom icon in Sileo and on the Packages card, add a JSON sidecar with the same filename as the `.deb` except ending in `.json`, for example `debs/MyPackage_1.0_iphoneos-arm64.json`:

  ```json
  {
    "icon": "assets/my-icon.png"
  }
  ```

### Dylib tweaks (`.dylib`)

- A `.dylib` alone is published as a raw download (for LiveContainer), but no `.deb` is built without an injection filter.
- Best: upload `Foo.plist` beside `Foo.dylib` (a normal Theos filter plist with a `Filter` dictionary).
- Or upload `Foo.json` beside it with `bundles`, `executables`, or `classes`, plus `package`, `name`, `version`, `author`, `description`, `depends`, and `section` as needed.
- The generated package is rootless (`iphoneos-arm64`) and installs to `/var/jb/Library/MobileSubstrate/DynamicLibraries/`.
