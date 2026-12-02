/**
 * Cross-browser custom UI component layer for ColabLLM Web Console.
 * Replaces OS-inconsistent native controls (<select>, <datalist> combobox,
 * checkbox, switch, range slider, search input, details disclosure) with
 * accessible custom DOM widgets that stay strictly two-way synced with
 * underlying form elements (including dynamic mutations and programmatic setters).
 *
 * Strictly Trusted-Types / CSP safe: pure DOM node construction only.
 */

const SVG_NS = "http://www.w3.org/2000/svg";

const selectRegistry = new WeakMap();
const checkRegistry = new WeakMap();
const rangeRegistry = new WeakMap();
const searchRegistry = new WeakMap();
const comboboxRegistry = new WeakMap();

let activeFloatingMenu = null;
let hooksInstalled = false;
let observerStarted = false;

function svgIcon(paths, size = 14) {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("viewBox", "0 0 16 16");
  svg.setAttribute("width", String(size));
  svg.setAttribute("height", String(size));
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "1.75");
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("stroke-linejoin", "round");
  svg.setAttribute("aria-hidden", "true");
  for (const d of paths) {
    const p = document.createElementNS(SVG_NS, "path");
    p.setAttribute("d", d);
    svg.appendChild(p);
  }
  return svg;
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

function clearNode(node) {
  while (node.firstChild) node.removeChild(node.firstChild);
}

function closeFloatingMenu(restoreFocus = false) {
  if (!activeFloatingMenu) return;
  const ctx = activeFloatingMenu;
  activeFloatingMenu = null;
  ctx.close(restoreFocus);
}

function positionFloatingMenu(anchorEl, menuEl, minWidth = 180) {
  const rect = anchorEl.getBoundingClientRect();
  const vw = document.documentElement.clientWidth;
  const vh = document.documentElement.clientHeight;
  menuEl.style.setProperty("--cl-menu-left", "0px");
  menuEl.style.setProperty("--cl-menu-width", "max-content");
  const measuredWidth = Math.ceil(menuEl.getBoundingClientRect().width || 0);
  const maxAllowed = Math.max(rect.width, Math.min(vw - 24, 480));
  const width = Math.min(vw - 16, Math.min(maxAllowed, Math.max(rect.width, minWidth, measuredWidth + 6)));
  const left = Math.max(8, Math.min(rect.left, vw - width - 8));
  const spaceBelow = vh - rect.bottom - 10;
  const spaceAbove = rect.top - 10;
  const openAbove = spaceBelow < 210 && spaceAbove > spaceBelow;
  const maxHeight = Math.max(120, Math.min(280, openAbove ? spaceAbove : spaceBelow));

  menuEl.style.setProperty("--cl-menu-left", `${Math.round(left)}px`);
  menuEl.style.setProperty("--cl-menu-width", `${Math.round(width)}px`);
  menuEl.style.setProperty("--cl-menu-max-h", `${Math.round(maxHeight)}px`);
  if (openAbove) {
    menuEl.classList.add("cl-menu-above");
    menuEl.style.setProperty("--cl-menu-top", `${Math.round(Math.max(8, rect.top - maxHeight - 6))}px`);
    menuEl.style.setProperty("--cl-menu-bottom", `${Math.round(vh - rect.top + 6)}px`);
  } else {
    menuEl.classList.remove("cl-menu-above");
    menuEl.style.setProperty("--cl-menu-top", `${Math.round(rect.bottom + 6)}px`);
    menuEl.style.removeProperty("--cl-menu-bottom");
  }
}

/* ------------------------------------------------------------------ *
 * 1. Custom <select>                                                 *
 * ------------------------------------------------------------------ */

function getSelectedOptionLabel(select) {
  const idx = select.selectedIndex;
  if (idx >= 0 && select.options[idx]) {
    return select.options[idx].textContent || select.options[idx].label || "";
  }
  if (select.options.length > 0) {
    return select.options[0].textContent || select.options[0].label || "";
  }
  return "请选择...";
}

function syncSelect(select) {
  const state = selectRegistry.get(select);
  if (!state) return;
  const label = getSelectedOptionLabel(select);
  state.labelEl.textContent = label;
  state.trigger.disabled = Boolean(select.disabled);
  state.wrapper.hidden = Boolean(select.hidden);
  state.wrapper.classList.toggle("is-disabled", Boolean(select.disabled));
  if (state.isOpen) {
    state.renderOptions(state.filterInput ? state.filterInput.value : "");
  }
}

function upgradeSelect(select) {
  if (!(select instanceof HTMLSelectElement)) return;
  if (selectRegistry.has(select) || select.multiple || select.size > 1 || select.classList.contains("cl-skip-upgrade")) {
    return;
  }

  select.classList.add("cl-native-proxy");
  select.setAttribute("aria-hidden", "true");
  select.tabIndex = -1;

  const wrapper = el("div", "cl-select");
  const trigger = el("button", "cl-select-trigger");
  trigger.type = "button";
  trigger.setAttribute("role", "combobox");
  trigger.setAttribute("aria-haspopup", "listbox");
  trigger.setAttribute("aria-expanded", "false");

  const ariaLabel = select.getAttribute("aria-label");
  if (ariaLabel) trigger.setAttribute("aria-label", ariaLabel);

  const labelEl = el("span", "cl-select-label");
  const arrowEl = el("span", "cl-select-chevron");
  arrowEl.appendChild(svgIcon(["M4 6l4 4 4-4"], 14));

  trigger.appendChild(labelEl);
  trigger.appendChild(arrowEl);
  wrapper.appendChild(trigger);
  select.after(wrapper);

  const portalMenu = el("div", "cl-select-menu");
  portalMenu.hidden = true;
  const searchWrap = el("div", "cl-menu-search");
  const searchIcon = el("span", "cl-menu-search-icon");
  searchIcon.appendChild(svgIcon(["M7 12a5 5 0 1 0 0-10 5 5 0 0 0 0 10z", "M11 11l3 3"], 13));
  const filterInput = el("input", "cl-menu-search-input");
  filterInput.type = "text";
  filterInput.placeholder = "筛选选项...";
  filterInput.setAttribute("aria-label", "筛选选项");
  searchWrap.appendChild(searchIcon);
  searchWrap.appendChild(filterInput);
  portalMenu.appendChild(searchWrap);

  const listEl = el("div", "cl-select-options");
  listEl.setAttribute("role", "listbox");
  portalMenu.appendChild(listEl);

  const ctx = {
    select,
    wrapper,
    trigger,
    labelEl,
    portalMenu,
    listEl,
    filterInput,
    isOpen: false,
    focusedIdx: -1,
    optionButtons: [],
    renderOptions(query = "") {
      clearNode(listEl);
      ctx.optionButtons = [];
      const q = String(query || "").trim().toLowerCase();
      const opts = Array.from(select.options);
      searchWrap.hidden = opts.length < 8;

      let currentGroup = null;
      let matchCount = 0;

      for (const opt of opts) {
        const text = opt.textContent || opt.label || "";
        if (q && !text.toLowerCase().includes(q) && !String(opt.value).toLowerCase().includes(q)) {
          continue;
        }
        matchCount += 1;
        const parentGroup = opt.parentElement instanceof HTMLOptGroupElement ? opt.parentElement : null;
        if (parentGroup && parentGroup !== currentGroup) {
          currentGroup = parentGroup;
          listEl.appendChild(el("div", "cl-select-group", parentGroup.label || ""));
        }

        const btn = el("button", "cl-select-option");
        btn.type = "button";
        btn.setAttribute("role", "option");
        btn.dataset.value = opt.value;
        const isSelected = opt.index === select.selectedIndex;
        btn.setAttribute("aria-selected", isSelected ? "true" : "false");
        btn.classList.toggle("is-selected", isSelected);
        if (opt.disabled) {
          btn.disabled = true;
          btn.classList.add("is-disabled");
        }

        const optText = el("span", "cl-option-text", text);
        const check = el("span", "cl-option-check");
        check.appendChild(svgIcon(["M3.5 8.5l3 3 6-6.5"], 13));
        btn.appendChild(optText);
        btn.appendChild(check);

        btn.addEventListener("click", (ev) => {
          ev.preventDefault();
          ev.stopPropagation();
          if (opt.disabled) return;
          select.selectedIndex = opt.index;
          syncSelect(select);
          closeFloatingMenu(true);
          select.dispatchEvent(new Event("input", { bubbles: true }));
          select.dispatchEvent(new Event("change", { bubbles: true }));
        });

        listEl.appendChild(btn);
        if (!opt.disabled) ctx.optionButtons.push(btn);
      }

      if (matchCount === 0) {
        listEl.appendChild(el("div", "cl-select-empty", "无匹配选项"));
      }
      ctx.focusedIdx = Math.max(0, ctx.optionButtons.findIndex((b) => b.classList.contains("is-selected")));
    },
    open() {
      if (select.disabled) return;
      if (activeFloatingMenu && activeFloatingMenu !== ctx) closeFloatingMenu(false);
      const mountHost = select.closest("dialog") || document.body;
      if (portalMenu.parentElement !== mountHost) {
        mountHost.appendChild(portalMenu);
      }
      filterInput.value = "";
      ctx.renderOptions("");
      portalMenu.hidden = false;
      ctx.isOpen = true;
      wrapper.classList.add("is-open");
      trigger.setAttribute("aria-expanded", "true");
      positionFloatingMenu(trigger, portalMenu);
      activeFloatingMenu = ctx;

      const selectedBtn = ctx.optionButtons.find((b) => b.classList.contains("is-selected"));
      if (selectedBtn && typeof selectedBtn.scrollIntoView === "function") {
        selectedBtn.scrollIntoView({ block: "nearest" });
      }
      if (!searchWrap.hidden) {
        filterInput.focus();
      } else if (ctx.optionButtons[ctx.focusedIdx]) {
        ctx.optionButtons[ctx.focusedIdx].focus();
      }
    },
    close(restoreFocus = false) {
      ctx.isOpen = false;
      portalMenu.hidden = true;
      wrapper.classList.remove("is-open");
      trigger.setAttribute("aria-expanded", "false");
      if (restoreFocus && typeof trigger.focus === "function") {
        trigger.focus();
      }
    },
    containsTarget(target) {
      return wrapper.contains(target) || portalMenu.contains(target);
    },
  };

  trigger.addEventListener("click", (ev) => {
    ev.preventDefault();
    ev.stopPropagation();
    if (ctx.isOpen) closeFloatingMenu(true);
    else ctx.open();
  });

  trigger.addEventListener("keydown", (ev) => {
    if (ev.key === "ArrowDown" || ev.key === "ArrowUp" || ev.key === "Enter" || ev.key === " ") {
      ev.preventDefault();
      ctx.open();
    }
  });

  filterInput.addEventListener("input", () => {
    ctx.renderOptions(filterInput.value);
  });

  portalMenu.addEventListener("keydown", (ev) => {
    const btns = ctx.optionButtons;
    if (ev.key === "Escape") {
      ev.preventDefault();
      ev.stopPropagation();
      closeFloatingMenu(true);
      return;
    }
    if (ev.key === "Tab") {
      closeFloatingMenu(false);
      return;
    }
    if (!btns.length) return;
    if (ev.key === "ArrowDown") {
      ev.preventDefault();
      ctx.focusedIdx = (ctx.focusedIdx + 1) % btns.length;
      btns[ctx.focusedIdx].focus();
    } else if (ev.key === "ArrowUp") {
      ev.preventDefault();
      ctx.focusedIdx = (ctx.focusedIdx - 1 + btns.length) % btns.length;
      btns[ctx.focusedIdx].focus();
    } else if (ev.key === "Home") {
      ev.preventDefault();
      ctx.focusedIdx = 0;
      btns[0].focus();
    } else if (ev.key === "End") {
      ev.preventDefault();
      ctx.focusedIdx = btns.length - 1;
      btns[ctx.focusedIdx].focus();
    }
  });

  select.addEventListener("change", () => syncSelect(select));

  const optObserver = new MutationObserver(() => syncSelect(select));
  optObserver.observe(select, { childList: true, subtree: true, attributes: true, characterData: true });

  selectRegistry.set(select, ctx);
  syncSelect(select);
}

/* ------------------------------------------------------------------ *
 * 2. Custom Searchable Combobox (<input list="...">)                 *
 * ------------------------------------------------------------------ */

function upgradeCombobox(input) {
  if (!(input instanceof HTMLInputElement)) return;
  const listId = input.getAttribute("list") || input.dataset.clListId;
  if (!listId || comboboxRegistry.has(input) || input.classList.contains("cl-skip-upgrade")) return;
  const datalist = document.getElementById(listId);
  if (!datalist) return;

  input.dataset.clListId = listId;
  input.removeAttribute("list");
  input.setAttribute("role", "combobox");
  input.setAttribute("aria-autocomplete", "list");
  input.setAttribute("aria-expanded", "false");
  input.setAttribute("autocomplete", "off");

  const wrap = el("div", "cl-combobox");
  input.before(wrap);
  wrap.appendChild(input);

  const toggleBtn = el("button", "cl-combobox-toggle");
  toggleBtn.type = "button";
  toggleBtn.setAttribute("aria-label", "展开模型建议列表");
  toggleBtn.appendChild(svgIcon(["M4 6l4 4 4-4"], 14));
  wrap.appendChild(toggleBtn);

  const menu = el("div", "cl-select-menu cl-combobox-menu");
  menu.hidden = true;
  const listEl = el("div", "cl-select-options");
  listEl.setAttribute("role", "listbox");
  menu.appendChild(listEl);

  const ctx = {
    isOpen: false,
    renderOptions(filterText = "") {
      clearNode(listEl);
      const q = String(filterText || "").trim().toLowerCase();
      const opts = Array.from(datalist.querySelectorAll("option"));
      let shown = 0;
      for (const opt of opts) {
        const val = opt.value || opt.textContent || "";
        const label = opt.label && opt.label !== val ? `${val} (${opt.label})` : val;
        if (q && !val.toLowerCase().includes(q) && !label.toLowerCase().includes(q)) continue;
        shown += 1;
        const btn = el("button", "cl-select-option", label);
        btn.type = "button";
        btn.setAttribute("role", "option");
        const isSel = input.value === val;
        btn.classList.toggle("is-selected", isSel);
        btn.setAttribute("aria-selected", isSel ? "true" : "false");
        btn.addEventListener("click", (ev) => {
          ev.preventDefault();
          ev.stopPropagation();
          input.value = val;
          closeFloatingMenu(false);
          input.focus();
          input.dispatchEvent(new Event("input", { bubbles: true }));
          input.dispatchEvent(new Event("change", { bubbles: true }));
        });
        listEl.appendChild(btn);
      }
      if (shown === 0) {
        listEl.appendChild(el("div", "cl-select-empty", opts.length ? "无匹配建议，可直接输入自定义 ID" : "暂无可选建议"));
      }
    },
    open(useFilter = false) {
      if (activeFloatingMenu && activeFloatingMenu !== ctx) closeFloatingMenu(false);
      const mountHost = input.closest("dialog") || document.body;
      if (menu.parentElement !== mountHost) mountHost.appendChild(menu);
      ctx.renderOptions(useFilter ? input.value : "");
      menu.hidden = false;
      ctx.isOpen = true;
      wrap.classList.add("is-open");
      input.setAttribute("aria-expanded", "true");
      positionFloatingMenu(wrap, menu, 220);
      activeFloatingMenu = ctx;
    },
    close() {
      ctx.isOpen = false;
      menu.hidden = true;
      wrap.classList.remove("is-open");
      input.setAttribute("aria-expanded", "false");
    },
    containsTarget(target) {
      return wrap.contains(target) || menu.contains(target);
    },
  };

  toggleBtn.addEventListener("click", (ev) => {
    ev.preventDefault();
    ev.stopPropagation();
    if (ctx.isOpen) closeFloatingMenu(false);
    else ctx.open(false);
  });

  input.addEventListener("input", () => {
    if (ctx.isOpen) ctx.renderOptions(input.value);
  });

  input.addEventListener("keydown", (ev) => {
    if (ev.key === "ArrowDown" && !ctx.isOpen) {
      ev.preventDefault();
      ctx.open(false);
    } else if (ev.key === "Escape" && ctx.isOpen) {
      ev.preventDefault();
      closeFloatingMenu(false);
    }
  });

  const dlObserver = new MutationObserver(() => {
    if (ctx.isOpen) ctx.renderOptions("");
  });
  dlObserver.observe(datalist, { childList: true, subtree: true, attributes: true });

  comboboxRegistry.set(input, ctx);
}

/* ------------------------------------------------------------------ *
 * 3. Custom Switch & Checkbox                                        *
 * ------------------------------------------------------------------ */

function syncCheck(input) {
  const rec = checkRegistry.get(input);
  if (!rec) return;
  rec.visual.classList.toggle("is-checked", Boolean(input.checked));
  rec.visual.classList.toggle("is-disabled", Boolean(input.disabled));
  if (rec.isSwitch) {
    input.setAttribute("aria-checked", input.checked ? "true" : "false");
  }
}

function upgradeCheck(input) {
  if (!(input instanceof HTMLInputElement) || input.type !== "checkbox") return;
  if (checkRegistry.has(input) || input.classList.contains("cl-skip-upgrade")) return;

  const isSwitch = input.hasAttribute("switch") || input.getAttribute("role") === "switch";
  input.classList.add("cl-native-check");
  if (isSwitch) input.setAttribute("role", "switch");

  const visual = el("span", isSwitch ? "cl-switch" : "cl-checkbox");
  visual.setAttribute("aria-hidden", "true");
  if (isSwitch) {
    visual.appendChild(el("span", "cl-switch-thumb"));
  } else {
    visual.appendChild(svgIcon(["M3.5 8.2l3 3.1 6-6.3"], 12));
  }

  input.after(visual);
  if (!input.closest("label")) {
    visual.addEventListener("click", (ev) => {
      ev.preventDefault();
      if (!input.disabled) input.click();
    });
  }

  input.addEventListener("change", () => syncCheck(input));
  checkRegistry.set(input, { visual, isSwitch });
  syncCheck(input);
}

/* ------------------------------------------------------------------ *
 * 4. Custom Range Slider                                             *
 * ------------------------------------------------------------------ */

function syncRange(input) {
  const rec = rangeRegistry.get(input);
  if (!rec) return;
  const min = Number(input.min || 0);
  const max = Number(input.max || 100);
  const val = Number(input.value || min);
  const pct = max > min ? Math.max(0, Math.min(100, ((val - min) / (max - min)) * 100)) : 0;
  rec.wrap.style.setProperty("--cl-range-pct", `${pct.toFixed(2)}%`);
  rec.wrap.classList.toggle("is-disabled", Boolean(input.disabled));
}

function upgradeRange(input) {
  if (!(input instanceof HTMLInputElement) || input.type !== "range") return;
  if (rangeRegistry.has(input) || input.classList.contains("cl-skip-upgrade")) return;

  const wrap = el("div", "cl-range");
  const track = el("div", "cl-range-track");
  const fill = el("div", "cl-range-fill");
  const thumb = el("div", "cl-range-thumb");
  track.appendChild(fill);
  track.appendChild(thumb);

  input.before(wrap);
  wrap.appendChild(track);
  wrap.appendChild(input);
  input.classList.add("cl-range-input");

  input.addEventListener("input", () => syncRange(input));
  input.addEventListener("change", () => syncRange(input));
  rangeRegistry.set(input, { wrap });
  syncRange(input);
}

/* ------------------------------------------------------------------ *
 * 5. Custom Search Field                                             *
 * ------------------------------------------------------------------ */

function syncSearch(input) {
  const rec = searchRegistry.get(input);
  if (!rec) return;
  rec.clearBtn.hidden = !input.value || Boolean(input.disabled);
}

function upgradeSearch(input) {
  if (!(input instanceof HTMLInputElement) || input.type !== "search") return;
  if (searchRegistry.has(input) || input.classList.contains("cl-skip-upgrade")) return;

  const wrap = el("div", "cl-search");
  const icon = el("span", "cl-search-icon");
  icon.appendChild(svgIcon(["M7 12a5 5 0 1 0 0-10 5 5 0 0 0 0 10z", "M11 11l3 3"], 14));

  const clearBtn = el("button", "cl-search-clear");
  clearBtn.type = "button";
  clearBtn.setAttribute("aria-label", "清除搜索内容");
  clearBtn.appendChild(svgIcon(["M4.5 4.5l7 7", "M11.5 4.5l-7 7"], 12));

  input.before(wrap);
  wrap.appendChild(icon);
  wrap.appendChild(input);
  wrap.appendChild(clearBtn);
  input.classList.add("cl-search-input");

  clearBtn.addEventListener("click", (ev) => {
    ev.preventDefault();
    input.value = "";
    syncSearch(input);
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("search", { bubbles: true }));
    input.focus();
  });

  input.addEventListener("input", () => syncSearch(input));
  input.addEventListener("change", () => syncSearch(input));
  searchRegistry.set(input, { wrap, clearBtn });
  syncSearch(input);
}

/* ------------------------------------------------------------------ *
 * 6. Custom <details> Disclosure Chevron                             *
 * ------------------------------------------------------------------ */

function upgradeDetails(detailsEl) {
  if (!(detailsEl instanceof HTMLDetailsElement)) return;
  const summary = detailsEl.querySelector(":scope > summary");
  if (!summary || summary.dataset.clSummary === "1") return;
  summary.dataset.clSummary = "1";
  summary.classList.add("cl-summary");
  const chev = el("span", "cl-summary-chevron");
  chev.appendChild(svgIcon(["M6 4l4 4-4 4"], 14));
  summary.prepend(chev);
}

/* ------------------------------------------------------------------ *
 * Prototype Hooks, Observer & Global Listeners                       *
 * ------------------------------------------------------------------ */

export function syncCustomControl(node) {
  if (node instanceof HTMLSelectElement) {
    syncSelect(node);
  } else if (node instanceof HTMLInputElement) {
    if (node.type === "checkbox") syncCheck(node);
    else if (node.type === "range") syncRange(node);
    else if (node.type === "search") syncSearch(node);
  }
}

export function upgradeTree(root = document) {
  if (!root || !(root instanceof Element || root instanceof Document || root instanceof DocumentFragment)) {
    return;
  }
  if (root instanceof HTMLSelectElement) upgradeSelect(root);
  if (root instanceof HTMLInputElement) {
    upgradeCheck(root);
    upgradeRange(root);
    upgradeSearch(root);
    upgradeCombobox(root);
  }
  if (root instanceof HTMLDetailsElement) upgradeDetails(root);

  root.querySelectorAll("select").forEach(upgradeSelect);
  root.querySelectorAll('input[type="checkbox"]').forEach(upgradeCheck);
  root.querySelectorAll('input[type="range"]').forEach(upgradeRange);
  root.querySelectorAll('input[type="search"]').forEach(upgradeSearch);
  root.querySelectorAll("input[list]").forEach(upgradeCombobox);
  root.querySelectorAll("details").forEach(upgradeDetails);
}

function installPrototypeHooks() {
  if (hooksInstalled) return;
  hooksInstalled = true;

  const selValDesc = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value");
  if (selValDesc && selValDesc.set && selValDesc.get) {
    Object.defineProperty(HTMLSelectElement.prototype, "value", {
      configurable: true,
      get() { return selValDesc.get.call(this); },
      set(v) {
        selValDesc.set.call(this, v);
        syncSelect(this);
      },
    });
  }

  const selIdxDesc = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "selectedIndex");
  if (selIdxDesc && selIdxDesc.set && selIdxDesc.get) {
    Object.defineProperty(HTMLSelectElement.prototype, "selectedIndex", {
      configurable: true,
      get() { return selIdxDesc.get.call(this); },
      set(v) {
        selIdxDesc.set.call(this, v);
        syncSelect(this);
      },
    });
  }

  const inpCheckedDesc = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "checked");
  if (inpCheckedDesc && inpCheckedDesc.set && inpCheckedDesc.get) {
    Object.defineProperty(HTMLInputElement.prototype, "checked", {
      configurable: true,
      get() { return inpCheckedDesc.get.call(this); },
      set(v) {
        inpCheckedDesc.set.call(this, v);
        syncCheck(this);
      },
    });
  }

  const inpValDesc = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value");
  if (inpValDesc && inpValDesc.set && inpValDesc.get) {
    Object.defineProperty(HTMLInputElement.prototype, "value", {
      configurable: true,
      get() { return inpValDesc.get.call(this); },
      set(v) {
        inpValDesc.set.call(this, v);
        syncRange(this);
        syncSearch(this);
      },
    });
  }
}

export function initCustomControls() {
  installPrototypeHooks();
  upgradeTree(document);

  if (!observerStarted) {
    observerStarted = true;

    document.addEventListener("mousedown", (ev) => {
      if (activeFloatingMenu && !activeFloatingMenu.containsTarget(ev.target)) {
        closeFloatingMenu(false);
      }
    });

    document.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape" && activeFloatingMenu) {
        ev.preventDefault();
        ev.stopPropagation();
        closeFloatingMenu(true);
      }
    }, true);

    window.addEventListener("resize", () => {
      if (activeFloatingMenu) closeFloatingMenu(false);
    });

    const domObserver = new MutationObserver((mutations) => {
      for (const mut of mutations) {
        if (mut.type === "childList") {
          mut.addedNodes.forEach((n) => {
            if (n instanceof Element) upgradeTree(n);
          });
        } else if (mut.type === "attributes" && mut.target instanceof Element) {
          syncCustomControl(mut.target);
        }
      }
    });

    domObserver.observe(document.body, {
      childList: true,
      subtree: true,
      attributes: true,
      attributeFilter: ["disabled", "hidden"],
    });
  }
}
