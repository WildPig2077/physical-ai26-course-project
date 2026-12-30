"use strict";
(() => {
  const $ = id => document.getElementById(id);
  const data = JSON.parse($("evidence").textContent);
  const pageNames = ["overview", "vision", "box", "transfer", "versions"];
  const base = "https://github.com/WildPig2077/physical-ai26-course-project/blob/main/docs/";
  const fmt = (x, precision = 2) => Number(x).toFixed(precision);
  const count = (rows, key) => rows.reduce((sum, r) => sum + r[key], 0);
  const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
  function docLink(el, path) {
    el.href = base + path;
    el.target = "_blank";
    el.rel = "noopener noreferrer";
  }
  document.querySelectorAll("[data-doc]").forEach(a => docLink(a, a.dataset.doc));
  function node(name, title, cls = "") {
    const item = document.createElement(name);
    if (title !== null) item.textContent = title;
    if (cls) item.className = cls;
    return item;
  }
  function button(text, parent, fn, label, cls) {
    const b = node("button", text, cls);
    if (label) b.setAttribute("aria-label", label);
    b.type = "button";
    b.addEventListener("click", fn);
    parent.append(b);
    return b;
  }
  function toggle(b, selected) {
    b.setAttribute("aria-pressed", String(selected));
  }
  function choose(id, attr, selected) {
    for (const b of $(id).querySelectorAll("button")) toggle(b, b.dataset[attr] === String(selected));
  }
  function bindGroup(id, attr, fn) {
    $(id).addEventListener("click", e => {
      const b = e.target.closest("button");
      if (b) fn(b.dataset[attr]);
    });
  }
  function tag(id, label, cls) {
    $(id).className = "tag " + cls;
    $(id).textContent = label;
  }
  function reading(parent, label, number, cls = "") {
    const part = node("div", null);
    part.append(node("small", label), node("b", number, cls));
    parent.append(part);
  }
  function cleanAngle(x) {
    return (x > 0 ? "+" : "") + Number(x.toFixed(1)) + "°";
  }

  // Both movies keep the real camera schedule. The same playback time represents
  // different simulation times, so show the timestamp of the retained frame.
  const films = ["entry", "advanced"].map((id, n) => {
    const v = $(id);
    v.poster = "data:image/png;base64," + data.posters[id];
    const bytes = Uint8Array.from(atob(data.clips[id]), c => c.charCodeAt(0));
    v.src = URL.createObjectURL(new Blob([bytes], {type: "video/mp4"}));
    v.muted = true;
    function stamp() {
      const idx = Math.max(0, Math.min(250, Math.floor((v.currentTime + 0.0005) * 30)));
      $(id + "-time").textContent = "模擬 " + fmt(data.time[idx][n]) + " 秒";
    }
    v.addEventListener("timeupdate", () => {
      if (!v.paused || v.currentTime > 0) stamp();
    });
    v.addEventListener("play", stamp);
    v.addEventListener("play", updateGroup);
    v.addEventListener("pause", updateGroup);
    v.addEventListener("seeked", stamp);
    v.addEventListener("error", () => {
      $(id + "-time").textContent = "瀏覽器未能播放 H.264，請開啟影像來源";
    });
    return v;
  });
  function updateGroup() {
    const playing = films.filter(v => !v.paused).length;
    $("both").textContent = ["一起播放", "一起從頭播放", "一起暫停"][playing];
  }
  $("both").addEventListener("click", () => {
    if (films.every(v => !v.paused)) {
      films.forEach(v => v.pause());
    } else {
      films.forEach(v => {
        v.currentTime = 0;
        v.play().catch(updateGroup);
      });
    }
  });
  let previous = null;
  function showPage() {
    const value = location.hash.slice(1);
    const active = pageNames.includes(value) ? value : "overview";
    for (const name of pageNames) $(name).hidden = name !== active;
    for (const a of document.querySelectorAll("nav a")) {
      if (a.hash === "#" + active) a.setAttribute("aria-current", "page");
      else a.removeAttribute("aria-current");
    }
    for (const v of films) {
      if (active !== "overview" && previous === "overview") {
        v.dataset.resume = String(!v.paused);
        v.pause();
      } else if (active === "overview" && previous !== "overview" &&
                 ((!previous && !motion.matches) || v.dataset.resume === "true")) {
        v.play().catch(() => {});
      }
    }
    if (previous) $(active).querySelector("h1").focus({preventScroll: true});
    window.scrollTo(0, 0);
    previous = active;
  }
  window.addEventListener("hashchange", showPage);
  for (const a of document.querySelectorAll('a[href^="#"]')) {
    a.addEventListener("click", event => {
      if (a.hash === location.hash) { event.preventDefault(); window.scrollTo(0, 0); }
    });
  }

  function viewCue(cue) {
    choose("cue", "cue", cue);
    const off = cue === 1;
    const nums = data.pairs.map(n => off ? n : 3);
    $("vision-score").replaceChildren(node("strong", nums.filter(n => n === 3).length + "/12"),
      node("span", "組擺位完成入盒"));
    $("vision-grid").replaceChildren();
    nums.forEach((n, i) => {
      const c = node("div", null, n === 3 ? "good" : "bad");
      c.append(node("em", String(i).padStart(2, "0")), node("span", n === 3 ? "✓" : n + " 顆"));
      c.setAttribute("aria-label", "擺位 " + i + "，最多 " + n + " 顆入盒");
      $("vision-grid").append(c);
    });
    $("vision-outcome").className = off ? "bad" : "good";
    $("vision-outcome").textContent = off ? "60 秒逾時" : "25.37 秒完成";
    $("vision-img").src = "data:image/jpeg;base64," + data.ablation[cue];
    $("vision-img").alt = off ? "開發場景 00，移除位置後只有紅色三角柱入盒" : "開發場景 00，依序抓取三顆積木並放進盒子";
    $("cue-text").textContent = off
      ? "把標準化座標和衍生特徵歸零，每題便下達同一組動作。第 00 題最後只有紅色三角柱入盒。"
      : "讓位置參與預測。第 00 題依序抓取藍、綠、紅三顆積木，第 1,522 步完成。";
  }
  bindGroup("cue", "cue", c => viewCue(Number(c)));
  viewCue(0);

  // Coordinates in the selector use the simulator's world axes.
  let layout = "A", x = 3, y = 0;
  const label = r => r.x_cm || r.y_cm ?
    (r.x_cm ? "X" : "Y") + ((r.x_cm || r.y_cm) > 0 ? "+" : "−") + Math.abs(r.x_cm || r.y_cm) : "原位";
  for (const l of "ABCDEF") {
    button(l, $("layouts"), () => { layout = l; showBox(); }, "排列 " + l).dataset.layout = l;
  }
  for (const r of data.box.filter(item => item.layout === "A")) {
    const b = button(label(r), $("offsets"), () => { x = r.x_cm; y = r.y_cm; showBox(); },
      (r.x_cm || r.y_cm) ? label(r) + " 公分" : "原位");
    b.style.gridColumn = 3 + r.x_cm / 3;
    b.style.gridRow = 3 - r.y_cm / 3;
    b.dataset.offset = label(r);
  }
  $("drift-case").addEventListener("click", () => {
    const max = data.box.reduce((a, b) => a.max_drift_mm > b.max_drift_mm ? a : b);
    layout = max.layout; x = max.x_cm; y = max.y_cm;
    showBox();
  });
  function showBox() {
    const r = data.box.find(i => i.layout === layout && i.x_cm === x && i.y_cm === y);
    choose("layouts", "layout", layout);
    choose("offsets", "offset", label(r));
    $("box-label").textContent = "排列 " + layout + " · " + label(r) + ((x || y) ? " cm" : "");
    tag("stable", r.stable ? "入盒且穩定" : "入盒，仍有移動", r.stable ? "good" : "warn");
    $("box-view").src = "data:image/webp;base64," + data.boxViews[r.view];
    $("box-view").alt = $("box-label").textContent + "，第 1,615 步前視與腕部相機";
    const result = $("box-results");
    result.replaceChildren();
    reading(result, "盒子平移", 10 * Math.hypot(x, y) + " mm");
    reading(result, "末 30 步最大位移", fmt(r.max_drift_mm, 3) + " mm", r.stable ? "good" : "warn");
    reading(result, "三顆首次同時入盒", fmt(r.first_step / 60) + " 秒");
    $("shifts").replaceChildren();
    for (const [key, obj] of [["blue","藍色圓柱"], ["green","綠色橋形"], ["red","紅色三角柱"]]) {
      reading($("shifts"), obj, fmt(r[key + "_open_shift_mm"], 3) + " mm");
    }
  }
  showBox();

  const badge = {good:"✓", bad:"×", warn:"◇"};
  function addCell(container, r, tone, text, fn) {
    const no = r.case.split("-")[1];
    const b = button(null, container, fn, r.case + "，" + text, "cell " + tone);
    b.title = r.case + " · " + text;
    b.dataset.case = r.case;
    b.append(node("span", badge[tone]), document.createTextNode(no));
    return b;
  }
  function selectCell(container, key) {
    for (const b of container.querySelectorAll(".cell")) {
      toggle(b, b.dataset.case === key);
      b.tabIndex = b.dataset.case === key ? 0 : -1;
    }
  }
  function navigation(container) {
    container.addEventListener("keydown", ev => {
      const grid = container.querySelector(".cells");
      const width = getComputedStyle(grid).gridTemplateColumns.split(" ").length;
      const moves = {ArrowLeft:-1, ArrowRight:1, ArrowUp:-width, ArrowDown:width};
      if (!Object.hasOwn(moves, ev.key)) return;
      const cells = [...container.querySelectorAll(".cell")];
      const target = cells.indexOf(ev.target);
      if (target < 0) return;
      ev.preventDefault();
      const step = cells[target + moves[ev.key]];
      if (step) { step.focus(); step.click(); }
    });
  }

  const trials = data.new.G4;
  const trans = $("trans-grid");
  function reason(r) {
    const has = metric => r.diagnostics.some(d => d.metric === metric);
    if (has("green_bridge_force")) return "通過，指尖曾碰橋";
    if (r.stacked) return "通過";
    if (has("span_offset")) return "屋頂放偏";
    if (has("red_tilt")) return "推後仍側倒";
    if (has("tool_bridge")) return "規劃未通過";
    return "接近後未起推";
  }
  const toneOf = r => r.stacked ? (r.diagnostics.length ? "warn" : "good") : "bad";
  function explain(r) {
    const get = metric => r.diagnostics.find(d => d.metric === metric);
    const edge = get("span_offset");
    if (edge) return "末 30 步都測到支撐，手臂也已離開。屋頂沿橋跨方向偏了 " +
      fmt(Math.abs(edge.min_hit)) + " mm，超出容許的 15 mm。到了第 1,200 步仍未對齊。";
    const hit = get("green_bridge_force");
    if (hit) return (hit.link === "panda_rightfinger" ? "右" : "左") + "指在第 " + hit.first_hit +
      "–" + hit.last_hit + " 步碰橋，峰值 " + fmt(hit.max_hit, 3) +
      " N。第 662 步的畫面拍在接觸結束後。後續抓放仍通過原判定。";
    if (get("red_tilt")) return "指尖已推動屋頂，但到第 440 步仍傾斜約 90°。視覺檢查未通過，沒有接著抓取。";
    const tool = get("tool_bridge");
    if (tool) return "起步時計算的工具對橋間隙為 " + fmt(tool.min_hit) +
      " mm，屋頂對橋間隙為 " + fmt(get("roof_bridge").min_hit) +
      " mm。兩者都小於要求的 5 mm，控制器取消起推。這些是規劃值。";
    const hand = get("palm_axis_max_abs");
    if (hand) return "起推檢查時手掌軸誤差達 " + fmt(hand.max_hit,3) +
      " mm，超出 2 mm。" + (get("finger_face_abs") ? "指腹誤差也超過 2.5 mm。" : "") +
      "手臂雖已靠近，控制器仍未下達推動命令。";
    return "推動後通過第 440 步的再觀察，完成夾持和放手。最後連續 30 步達標，屋頂由綠橋支撐。";
  }
  let trialIndex = 0;
  $("prev-case").addEventListener("click", () => pickTransfer(trials[(trialIndex + 47) % 48]));
  $("next-case").addEventListener("click", () => pickTransfer(trials[(trialIndex + 1) % 48]));
  $("flip-case").addEventListener("click", () => pickTransfer(trials[trialIndex ^ 1]));
  function pickTransfer(r) {
    trialIndex = trials.indexOf(r);
    selectCell(trans, r.case);
    const p = r.pose, set = data.strips[r.case], n = set.steps.length;
    const rows = Math.ceil(n / 3);
    $("new-title").textContent = r.case + " · " + cleanAngle(p.red_roll_deg);
    tag("new-outcome", reason(r), toneOf(r));
    const frame = $("capture");
    frame.style.backgroundImage = 'url("data:image/webp;base64,' + set.image + '")';
    frame.style.backgroundSize = "300% " + (100 * rows) + "%";
    function selectFrame(index) {
      const s = set.steps[index], t = set.capture[index];
      choose("captures", "index", index);
      frame.style.backgroundPosition = (index % 3 * 50) + "% " + (Math.floor(index / 3) * 100 / (rows - 1)) + "%";
      frame.setAttribute("aria-label", r.case + " 改良版 G4，第 " + t + " 步前視畫面");
      $("frame-note").textContent = "取像 " + t + " 步（" + fmt(t / 60) + " 秒）" +
        (s !== t ? "，存檔 " + s + " 步" : "") + "。回合結束於 " + r.steps +
        " 步。" + (index === n - 1 && t < r.steps ? "這張影像早於終局，結果依物理紀錄。" : "");
    }
    $("captures").replaceChildren();
    set.steps.forEach((n, i) => {
      const b = button(n === 0 ? "起步" : n, $("captures"), () => selectFrame(i), "存檔第 " + n + " 步");
      b.dataset.index = i;
    });
    let opening = n - 1;
    if (toneOf(r) === "warn") opening = set.steps.indexOf(662);
    if (r.termination === "plan_rejected") opening = 0;
    if (reason(r) === "接近後未起推") opening = set.steps.indexOf(174);
    selectFrame(opening);
    $("finding").textContent = explain(r);
    $("pose").textContent = "幾何中心（公尺）與偏航角。紅頂 (" + fmt(p.red_x_m, 3) + ", " +
      fmt(p.red_y_m, 3) + ") " + cleanAngle(p.red_yaw_deg) + "，綠橋 (" + fmt(p.green_x_m, 3) +
      ", " + fmt(p.green_y_m, 3) + ") " + cleanAngle(p.green_yaw_deg) + "。A 和 G4 " +
      (r.same_full_action ? "全程命令相同。" : "過程中曾下達不同命令，判定結果相同。");
  }
  for (const seed of [9324, 9325]) {
    const group = trials.filter(r => r.case.startsWith(seed + "-"));
    const title = node("div", "種子 " + seed, "seed");
    title.append(node("span", count(group,"stacked") + " / 24 通過"));
    trans.append(title);
    for (const roll of [-90, 90]) {
      const row = node("div", null, "direction");
      const grid = node("div", null, "cells");
      for (const r of group.filter(item => item.pose.red_roll_deg === roll)) {
        addCell(grid, r, toneOf(r), reason(r), () => pickTransfer(r));
      }
      row.append(node("small", cleanAngle(roll)), grid);
      trans.append(row);
    }
  }
  for (const failure of ["規劃未通過", "接近後未起推", "推後仍側倒", "屋頂放偏"]) {
    const cases = trials.filter(r => reason(r) === failure);
    const b = button(failure, $("fail-jump"), () => {
      const active = trans.querySelector(".cell[aria-pressed=true]").dataset.case;
      const i = cases.findIndex(r => r.case === active);
      pickTransfer(cases[(i + 1) % cases.length]);
    });
    b.prepend(node("b", cases.length + " 題"));
    b.title = "依序查看" + cases.map(r => r.case).join("、");
  }
  navigation(trans);
  pickTransfer(trials[0]);

  // Choose a fixed demonstration fit before comparing like-for-like trials.
  const variants = {A:"原版", B:"擴大抓點搜尋", G2:"重選抓點與補推", G4:"加入指墊平移"};
  const arms = Object.keys(variants);
  let fit = "55", rule = "stacked", arm = "G4", current = "9322-58";
  const dev = $("dev-grid");
  const verdict = r => r.stacked ? "通過原判定" : r.placed ? "只有線速未過" :
    r.termination === "followup_plan_rejected" ? "抓取規劃未過" : "未能接續抓取";
  function devTone(r) {
    if (r[rule]) return "good";
    return r.placed ? "warn" : "bad";
  }
  function devCase(id) {
    current = id;
    selectCell(dev, id);
    $("case-heading").textContent = "同題比較 · " + id;
    $("comparison").replaceChildren();
    for (const a of arms) {
      const r = data.dev[fit][a].find(i => i.case === id);
      const q = node("div", null);
      q.append(node("b", a + "　" + verdict(r), devTone(r)));
      q.append(node("small", "第 " + r.steps + " 步結束" + (r.table_contact ? " · 碰桌 " + r.table_ticks + " 步" : "") +
        (r.pad_slide ? " · 有平移" : "")));
      $("comparison").append(q);
    }
    let detail = "題號相同代表指定相同起點，重設後的實際物理量和畫面仍可能不同。";
    if (id === "9322-58") {
      detail = fit === "55"
        ? "這是 55 筆模型唯一觸發指墊平移的一題。G2 與 G4 到第 236 步的命令一致，第 237 步開始分開，G4 平移 6.436 mm 後翻正。"
        : "7 筆模型同樣出現 G2 未過、G4 成功，但首步命令已有差異，而且 G4 未觸發指墊平移。";
    } else if (id === "9322-70") {
      detail = fit === "55"
        ? "B 雖通過，左指曾有一步碰桌。這項接觸另列診斷，保留原始分數。"
        : "A 與 B 的規劃間隙不足。G4 重新選取抓點後放妥。B 在這 96 題都沒真正用到額外下降 4 mm。";
    }
    $("dev-note").textContent = detail;
  }
  function showDev() {
    const groups = data.dev[fit], rows = groups[arm];
    choose("models", "fit", fit);
    choose("rules", "rule", rule);
    choose("bars", "arm", arm);
    for (const a of arms) {
      const b = $("bars").querySelector('[data-arm="' + a + '"]');
      const n = count(groups[a], rule);
      b.querySelector("b").textContent = n + "/96";
      b.querySelector("i").style.width = 100 * n / 96 + "%";
    }
    const original = rule === "stacked";
    $("version-question").textContent = "放妥 " + count(rows, "placed") + " 題，為什麼只有 " +
      count(rows, "stacked") + " 題成功？";
    $("dev-title").textContent = arm + " · " + variants[arm];
    $("dev-total").textContent = count(rows, rule) + " / 96";
    $("rule-text").textContent = original
      ? "原判定要求連續 30 步對齊、開爪、撤手，兩件積木線速都低於 15 mm/s。另檢查承重。"
      : "只檢視對齊、開爪、撤手和承重，暫時不計線速。原始成績保持不變。";
    $("dev-story").textContent = arm + " 有 " + count(rows, "speed_only") + " 題已放妥但線速未過。" +
      (arm === "G4" ? "指墊平移實際觸發 " + count(rows, "pad_slide") + " 題。" :
       arm === "B" ? "搜尋時允許多降 4 mm。" + (fit === "7" ? "此模型沒有一次實際用到額外下降。" : "") : "");
    dev.replaceChildren();
    for (const seed of [9318, 9321, 9322, 9323]) {
      const batch = rows.filter(r => r.case.startsWith(seed + "-"));
      const title = node("div", "種子 " + seed, "seed");
      title.append(node("span", count(batch, rule) + " / 24"));
      const grid = node("div", null, "cells");
      batch.forEach(r => addCell(grid, r, devTone(r), verdict(r), () => devCase(r.case)));
      dev.append(title, grid);
    }
    docLink($("dev-link"), fit === "55" ? "advanced-level/house-grasp-review.md" : "advanced-level/house-seven-recheck.md");
    devCase(current);
  }
  for (const a of arms) {
    const b = button(null, $("bars"), () => { arm = a; showDev(); }, null, "arm");
    b.dataset.arm = a;
    const line = node("span", null, "bar-label");
    line.append(node("span", a + " · " + variants[a]), node("b", ""));
    const track = node("span", null, "track");
    track.append(node("i", ""));
    b.append(line, track);
  }
  $("speed-next").addEventListener("click", () => {
    const rows = data.dev[fit][arm];
    const index = rows.findIndex(r => r.case === current);
    const next = rows.slice(index + 1).concat(rows.slice(0, index + 1)).find(r => r.speed_only);
    if (next) {
      devCase(next.case);
      $("case-heading").parentElement.scrollIntoView({block:"nearest"});
    }
  });
  navigation(dev);
  bindGroup("models", "fit", val => { fit = val; showDev(); });
  bindGroup("rules", "rule", val => { rule = val; showDev(); });
  showDev();
  showPage();
})();
