# NerdWorld

NerdWorld is a self-updating static repo for iOS apps and jailbreak tweaks. Put
files in the right folder, push to `main`, and GitHub Actions rebuilds the
website and every source index.

**Live site:** https://ttvnnerdword.github.io/NerdWorld/

## Add a source

| Client | What to add |
| --- | --- |
| **Sileo / Zebra / APT** | `https://ttvnnerdword.github.io/NerdWorld/` |
| **SideStore / AltStore / LiveContainer** | `https://ttvnnerdword.github.io/NerdWorld/apps.json` |
| **ESign** | `https://ttvnnerdword.github.io/NerdWorld/esign.json` |
| **Feather** | `https://ttvnnerdword.github.io/NerdWorld/feather.json` |
| **Scarlet** | `https://ttvnnerdword.github.io/NerdWorld/scarlet.json` |
| **GBox** | `https://ttvnnerdword.github.io/NerdWorld/gbox.json` |
| **LiveContainer raw tweaks** | Open `tweaks.json` on the site and download a `.dylib`, then import it in LiveContainer's Tweaks tab. |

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
`main`, then deploys the result with GitHub Pages. No binaries or generated
indexes are committed by the workflow — input files are the source of truth.

Generated files include:

- `apps.json` — AltStore source format, shared by SideStore and LiveContainer.
- `esign.json`, `feather.json`, `scarlet.json`, `gbox.json` — other client formats.
- `Packages`, `Packages.gz`, `Packages.bz2`, `Packages.xz`, `Release` — APT repo metadata.
- `tweaks.json` and `packages.json` — JSON summaries used by the landing page.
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
or icon/header paths. `baseUrl` must match the public Pages URL unless you pass
`--base-url`. To use a custom domain, update `baseUrl` too.

## Limits and notes

- GitHub Pages is static hosting, with a recommended published-site size of
  about 1 GB. Large IPA collections should use GitHub Releases or another host.
- Repos are unsigned by default. Sileo/Zebra can still add them; signing would
  need a private key kept in GitHub Actions secrets.
- This project is MIT licensed. That license covers the generator and site
  code — only upload app/tweak binaries you have the right to distribute.
