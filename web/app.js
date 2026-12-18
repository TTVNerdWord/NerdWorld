const absolute = (name) => new URL(name, window.location.href).href;
const text = (value) => document.createTextNode(value == null ? "" : String(value));
const node = (tag, attributes, ...children) => {
  const element = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes || {})) {
    if (value == null || value === false) continue;
    if (name === "class") element.className = value;
    else if (name === "text") element.append(text(value || ""));
    else element.setAttribute(name, String(value));
  }
  for (const child of children.flat()) {
    if (child == null || child === false) continue;
    element.append(typeof child === "string" ? text(child) : child);
  }
  return element;
};

const formatBytes = (value) => {
  const bytes = Number(value) || 0;
  if (bytes < 1024) return bytes + " B";
  const units = ["KB", "MB", "GB"];
  let amount = bytes;
  let unit = -1;
  do { amount /= 1024; unit += 1; } while (amount >= 1024 && unit < units.length - 1);
  return amount.toFixed(amount >= 100 ? 0 : amount >= 10 ? 1 : 2) + " " + units[unit];
};

const getJSON = async (name) => {
  const response = await fetch(absolute(name), { cache: "no-store" });
  if (!response.ok) throw new Error(name + " returned HTTP " + response.status);
  return response.json();
};

const toast = document.getElementById("toast");
let toastTimer;
const showToast = (message) => {
  toast.textContent = message;
  toast.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.remove("show"), 1800);
};

const fallbackCopy = (value) => {
  const area = document.createElement("textarea");
  area.value = value;
  area.style.position = "fixed";
  area.style.opacity = "0";
  document.body.appendChild(area);
  area.select();
  let worked = false;
  try { worked = document.execCommand("copy"); } catch (_) { worked = false; }
  area.remove();
  return worked;
};

const copyValue = async (value) => {
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(value);
    } else if (!fallbackCopy(value)) {
      throw new Error("copy failed");
    }
    showToast("Copied to clipboard");
  } catch (_) {
    showToast("Select the URL and copy it manually");
  }
};

const sourceIds = {
  "alt-url": absolute("apps.json"),
  "apt-url": absolute("./"),
  "esign-url": absolute("esign.json"),
  "feather-url": absolute("feather.json"),
  "scarlet-url": absolute("scarlet.json"),
  "gbox-url": absolute("gbox.json"),
};
for (const [id, value] of Object.entries(sourceIds)) {
  const element = document.getElementById(id);
  if (element) element.textContent = value;
}
const githubLink = document.getElementById("github-link");
if (githubLink) githubLink.href = "https://github.com/TTVNerdWord/NerdWorld";

document.addEventListener("click", (event) => {
  const button = event.target.closest(".copy-button");
  if (!button) return;
  const target = document.getElementById(button.dataset.copyTarget);
  if (target) copyValue(target.textContent);
});

const appendEmpty = (container, message) => {
  container.replaceChildren(node("p", { class: "empty", text: message }));
};

const renderApps = (apps) => {
  const list = document.getElementById("app-list");
  document.getElementById("app-count").textContent = apps.length;
  if (!apps.length) {
    appendEmpty(list, "No apps published yet. Add an .ipa to ipas/ and push.");
    return;
  }
  const pieces = [];
  for (const app of apps) {
    const latest = (app.versions && app.versions[0]) || {};
    const actions = node("div", { class: "item-actions" });
    if (latest.downloadURL) {
      actions.append(node("a", {
        class: "download-link",
        href: latest.downloadURL,
        text: "Download IPA · " + formatBytes(latest.size),
      }));
    }
    if (latest.date) actions.append(node("span", { class: "muted-link", text: latest.date }));
    if ((app.versions || []).length > 1) {
      actions.append(node("span", { class: "muted-link", text: app.versions.length + " versions" }));
    }
    pieces.push(node("article", { class: "item" },
      node("img", { class: "item-icon", src: app.iconURL, alt: "", loading: "lazy", width: 58, height: 58 }),
      node("div", { class: "item-body" },
        node("div", { class: "item-heading" },
          node("h3", { text: app.name }),
          latest.version ? node("span", { class: "version", text: "v" + latest.version }) : null,
        ),
        node("p", { class: "byline", text: app.developerName || "" }),
        app.subtitle ? node("p", { class: "byline", text: app.subtitle }) : null,
        node("p", { class: "desc", text: app.localizedDescription || "" }),
        actions,
      ),
    ));
  }
  list.replaceChildren(...pieces);
};

const renderPackages = (packages) => {
  const list = document.getElementById("package-list");
  document.getElementById("package-count").textContent = packages.length;
  if (!packages.length) {
    appendEmpty(list, "No packages published yet. Add a .deb to debs/ or a filtered .dylib to dylibs/ and push.");
    return;
  }
  list.replaceChildren(...packages.map((pkg) => node("article", { class: "item" },
    node("div", { class: "item-body" },
      node("div", { class: "item-heading" },
        node("h3", { text: pkg.name || pkg.package }),
        node("span", { class: "version", text: pkg.version || "" }),
      ),
      node("p", { class: "byline", text: (pkg.section || "Package") + " · " + pkg.package + " · " + pkg.architecture }),
      node("p", { class: "desc", text: pkg.description || "" }),
      node("div", { class: "item-actions" },
        pkg.downloadURL ? node("a", { class: "download-link", href: pkg.downloadURL, text: "Download .deb · " + formatBytes(pkg.size) }) : null,
      ),
    ),
  )));
};

const renderDylibs = (tweaks) => {
  const list = document.getElementById("dylib-list");
  document.getElementById("dylib-count").textContent = tweaks.length;
  if (!tweaks.length) {
    appendEmpty(list, "No raw dylibs yet. Add a .dylib to dylibs/ (plus a .plist or .json filter to auto-build a .deb) and push.");
    return;
  }
  list.replaceChildren(...tweaks.map((tweak) => node("article", { class: "item" },
    node("div", { class: "item-body" },
      node("div", { class: "item-heading" },
        node("h3", { text: tweak.name || tweak.package }),
        tweak.version ? node("span", { class: "version", text: "v" + tweak.version }) : null,
      ),
      node("p", { class: "byline", text: tweak.package || "" }),
      node("p", { class: "desc", text: tweak.description || "" }),
      node("div", { class: "item-actions" },
        tweak.downloadURL ? node("a", { class: "download-link", href: tweak.downloadURL, text: "Download .dylib · " + formatBytes(tweak.size) }) : null,
        tweak.packageURL ? node("a", { class: "download-link", href: tweak.packageURL, text: "Installable .deb" }) : node("span", { class: "muted-link", text: "Raw only — add a filter to build a .deb" }),
      ),
    ),
  )));
};

Promise.allSettled([getJSON("site-info.json"), getJSON("apps.json"), getJSON("packages.json"), getJSON("tweaks.json")]).then((results) => {
  const [siteResult, appsResult, packagesResult, tweaksResult] = results;
  if (siteResult.status === "fulfilled") {
    const site = siteResult.value;
    const canonicalIds = {
      "alt-url": site.sources && site.sources.apps,
      "apt-url": site.sources && site.sources.apt,
      "esign-url": site.sources && site.sources.esign,
      "feather-url": site.sources && site.sources.feather,
      "scarlet-url": site.sources && site.sources.scarlet,
      "gbox-url": site.sources && site.sources.gbox,
    };
    for (const [id, value] of Object.entries(canonicalIds)) {
      const element = document.getElementById(id);
      if (element && value) element.textContent = value;
    }
    if (githubLink && site.website) githubLink.href = site.website;
  }
  if (appsResult.status === "fulfilled") renderApps(appsResult.value.apps || []);
  else appendEmpty(document.getElementById("app-list"), "Could not load apps.json.");
  if (packagesResult.status === "fulfilled") renderPackages(packagesResult.value.packages || []);
  else appendEmpty(document.getElementById("package-list"), "Could not load packages.json.");
  if (tweaksResult.status === "fulfilled") renderDylibs(tweaksResult.value.tweaks || []);
  else appendEmpty(document.getElementById("dylib-list"), "Could not load tweaks.json.");
});
