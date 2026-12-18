# NerdWorld

NerdWorld is a self-updating static repo for iOS apps and jailbreak tweaks. Put
files in the right folder, push to `main`, and GitHub Actions rebuilds the
website and every source index.

**Repository:** https://github.com/TTVNerdWord/NerdWorld

**Landing pages:** [GitHub Pages](https://ttvnnerdword.github.io/NerdWorld/) ·
[raw.githack preview](https://raw.githack.com/TTVNerdWord/NerdWorld/gh-pages/index.html)

The package files are always available straight from the generated `gh-pages`
branch on GitHub's raw CDN, even when GitHub Pages has one of its occasional
account/cache hiccups. Use the raw URLs below when adding a source. The landing
page reads the same generated files.

## Add a source

| Client | What to add |
| --- | --- |
| **Sileo / Zebra / APT** | `https://raw.githubusercontent.com/TTVNerdWord/NerdWorld/gh-pages/` |
| **SideStore / AltStore / LiveContainer** | `https://raw.githubusercontent.com/TTVNerdWord/NerdWorld/gh-pages/apps.json` |
| **ESign** | `https://raw.githubusercontent.com/TTVNerdWord/NerdWorld/gh-pages/esign.json` |
| **Feather** | `https://raw.githubusercontent.com/TTVNerdWord/NerdWorld/gh-pages/feather.json` |
| **Scarlet** | `https://raw.githubusercontent.com/TTVNerdWord/NerdWorld/gh-pages/scarlet.json` |
| **GBox** | `https://raw.githubusercontent.com/TTVNerdWord/NerdWorld/gh-pages/gbox.json` |
| **LiveContainer raw tweaks** | Open `https://raw.githubusercontent.com/TTVNerdWord/NerdWorld/gh-pages/tweaks.json`, download a `.dylib`, then import it in LiveContainer's Tweaks tab. |

The landing page shows all of these URLs with copy buttons.

## Upload files — no coding needed

On GitHub, open the folder and use **Add file → Upload files**, then commit.
You can also drag files into a normal git clone and push.

| Folder | Put this there | Result |
| --- | --- | --- |
| `ipas/` | `.ipa` files | Auto-generates `apps.json`, `esign.json`, `feather.json`, `scarlet.json`, and `gbox.json`. |
| `debs/` | Finished `.deb` files | Indexed for Sileo/Zebra/APT with checksums and `Release` metadata. |
| `dylibs/` | Raw `.dylib` tweak binaries | Raw downloads for LiveContainer, and an automatic rootless `.deb` when a filter is available. |

### IPAs

- NerdWorld reads name, bundle ID, version, build number, minimum iOS version,
  privacy usage descriptions, and an icon (best effort) from the IPA itself.
- Apps are grouped by bundle ID. Upload each new version as a **new file** and
  keep older files if you want old versions to remain downloadable. Do not
  overwrite a file that an existing source version points to.
- Only upload your own builds or apps you have permission to distribute.
  NerdWorld does not decrypt, crack, or modify IPAs for you.
- Apple's asset-catalog-only icons may not be extractable. NerdWorld then uses
  the NerdWorld icon as a fallback.
- Optional pretty metadata: put `MyApp.json` next to `MyApp.ipa`:

  ```json
  {
    "name": "My App",
    "developerName": "NerdWord",
    "subtitle": "A short subtitle",
    "localizedDescription": "A longer description for the source.",
    "category": "utilities",
    "tintColor": "#8B5CF6",
    "icon": "assets/my-icon.png"
  }
  ```

  `category` must be one of AltStore's values (`developer`, `entertainment`,
  `games`, `lifestyle`, `other`, `photo-video`, `social`, `utilities`).

### Finished debs

- Any valid Debian package can go in `debs/`. Its original control metadata is
  preserved. The filename in the apt pool is normalized for you.
- Versions and architectures are read from each package. Rootless and rootful
  packages can coexist; use the correct package manager dependencies for your
  tweak.
- Duplicate package/version/architecture entries with different bytes fail the
  build on purpose so the index never points at an ambiguous file.

### Raw dylibs

A raw `.dylib` alone can be injected by LiveContainer, but MobileSubstrate /
ElleKit on iOS 9+ requires a filter plist next to the dylib. For each
`Foo.dylib` in `dylibs/`:

1. **Best:** also upload `Foo.plist` (the normal Theos filter plist with a
   `Filter` dictionary). It is copied into the generated package.
2. **Or:** upload `Foo.json` with `bundles`, `executables`, or `classes` to
   auto-generate the filter.
3. **Or:** upload the dylib alone. It is still published as a raw download for
   LiveContainer, but no `.deb` is generated (there is nothing safe to inject
   it into without a filter).

The generated `.deb` is rootless (`iphoneos-arm64`) and installs
`Foo.dylib` and `Foo.plist` into
`/var/jb/Library/MobileSubstrate/DynamicLibraries/`.

Optional `dylibs/Foo.json`:

```json
{
  "package": "com.nerdword.example",
  "name": "Example Tweak",
  "version": "1.0.0",
  "author": "NerdWord",
  "description": "What this tweak does.",
  "bundles": ["com.apple.springboard"],
  "executables": ["SpringBoard"],
  "depends": "mobilesubstrate | ellekit"
}
```

Set `version` and bump it when uploading a changed dylib, otherwise Sileo will
not see a new version. If `Foo.plist` exists, it takes priority over filter
lists in `Foo.json`. Raw dylibs are not signed by NerdWorld; LiveContainer can
re-sign imported tweaks itself.

## How it works

`.github/workflows/pages.yml` runs `scripts/build_repo.py` on every push to
`main`, then publishes the generated files to a fresh `gh-pages` branch. The
workflow does not commit generated indexes to `main` — input files are the
source of truth. A GitHub Pages site can serve the same `gh-pages` branch.

Generated files include:

- `apps.json` — AltStore source format, shared by SideStore and LiveContainer.
- `esign.json`, `feather.json`, `scarlet.json`, `gbox.json` — other client formats.
- `Packages`, `Packages.gz`, `Packages.bz2`, `Packages.xz`, `Release` — APT repo metadata.
- `tweaks.json` and `packages.json` — JSON summaries used by the landing page.
- `site-info.json` — canonical source URLs used by the landing page.
- `pool/main/*.deb`, `ipas/*.ipa`, `dylibs/*.dylib`, `icons/*` — downloadable files.

The generator needs Python 3.9+ and `dpkg-deb` (included on Ubuntu runners).
No third-party Python packages are used.

## Test locally

```sh
python3 -m unittest discover -s tests -v
python3 scripts/build_repo.py --output _site
python3 -m http.server 8000 --directory _site
```

The tests build synthetic IPAs, a synthetic deb, and a fake Mach-O dylib in a
temporary directory. They do not upload or publish anything.

## Configuration

Edit `repo.json` to change the source name, description, tint colour, author,
or icon/header paths. `baseUrl` is the raw URL prefix where generated files are
served unless you pass `--base-url`. If you enable Pages or a custom domain,
you can point `baseUrl` there instead.

## Limits and notes

- Generated files are force-pushed to `gh-pages` as a single fresh commit on
  each build, so that branch does not accumulate old binaries. Your `main`
  history still keeps every version you commit. GitHub blocks individual files
  over 100 MB, so split or avoid IPAs above that size.
- The pretty landing page depends on GitHub Pages. The raw source URLs work
  independently of Pages.
- Repos are unsigned by default. Sileo/Zebra can still add them; signing would
  need a private key kept in GitHub Actions secrets.
- This project is MIT licensed. That license covers the generator and site
  code — only upload app/tweak binaries you have the right to distribute.
