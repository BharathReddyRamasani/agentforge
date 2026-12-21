(() => {
  "use strict";
  const config = /*CONFIG*/;
  const root = document.querySelector(".af-shell");
  const pages = Array.from(root.querySelectorAll(".af-page"));
  const nav = Array.from(root.querySelectorAll("aside nav button"));
  const back = root.querySelector(".af-back");
  const current = root.querySelector("aside output");
  const history = [];
  let selected = 0;
  function navigate(index, remember = true) {
    if (!pages[index]) return;
    if (remember && index !== selected) history.push(selected);
    selected = index;
    nav.forEach((node,i) => node.setAttribute("aria-current", i === index ? "page" : "false"));
    back.disabled = history.length === 0;
    const page = pages[index];
    const bar = root.querySelector("aside");
    if (matchMedia("(max-width:760px)").matches) {
      page.style.scrollMarginTop = (bar.offsetHeight + 16) + "px";
      nav[index].scrollIntoView({block:"nearest", inline:"center"});
    }
    page.focus({preventScroll:true});
    page.scrollIntoView({block:"start"});
    const rect = page.getBoundingClientRect();
    if (rect.bottom > 0 && rect.top < innerHeight && document.activeElement === page)
      current.textContent = page.querySelector("h2").textContent;
  }
  nav.forEach((button, i) => button.addEventListener("click", () => navigate(i)));
  nav[0].setAttribute("aria-current", "page");
  back.addEventListener("click", () => navigate(history.pop(), false));
  const controls = new Map(Array.from(root.querySelectorAll("[data-testid]"), el => [el.dataset.testid, el]));
  const get = id => controls.get(id);
  const records = config.records.slice();
  const lists = new Map([["", records]]);
  function collection(name = "") {
    if (!lists.has(name)) {
      const prefix = name.toLowerCase() + ":";
      lists.set(name, config.records.filter(row => row.toLowerCase().startsWith(prefix))
        .map(row => row.slice(prefix.length).trim()));
    }
    return lists.get(name);
  }
  // A handler may write a formatted summary before refreshing its list.
  // Only preserve text written during this click, never the previous result.
  const changes = new MutationObserver(() => {});
  function renderInto(target, rows) {
    const output = get(target);
    if (!output || output.tagName !== "OUTPUT") throw new Error("Unknown result control: " + target);
    if (/(^|[-_])summary($|[-_])/i.test(target)) {
      const written = changes.takeRecords().some(m => output.contains(m.target));
      if (written && output.textContent.trim()) return;
      output.textContent = rows.length
        ? rows.length + (rows.length === 1 ? " result: " : " results: ") + rows.join(", ")
        : "0 results. No matching records";
      return;
    }
    output.replaceChildren();
    for (const value of rows) {
      const row = document.createElement("span");
      row.style.display = "block";
      row.textContent = String(value);
      output.append(row);
    }
    if (!rows.length) output.textContent = "No matching records";
  }
  let activeList;
  root.addEventListener("click", event => {
    changes.disconnect();
    changes.observe(root, {childList:true, characterData:true, subtree:true});
    const button = event.target.closest("button[data-testid]");
    activeList = button && Object.hasOwn(config.listResults || {}, button.dataset.testid)
      ? config.listResults[button.dataset.testid] : null;
    setTimeout(() => { activeList = null; }, 0);
  }, true);
  root.addEventListener("click", () => { activeList = null; changes.disconnect(); });
  function render(rows, name = "") {
    if (!name && activeList) renderInto(activeList, rows);
    if (name && get(name)?.tagName === "OUTPUT") renderInto(name, rows);
    root.querySelectorAll(".af-records").forEach(container => {
      if ((container.dataset.list || "") !== name) return;
      container.replaceChildren();
      const title = document.createElement("h3");
      title.textContent = rows.length ? (name || "Records") : "No matching records";
      container.append(title);
      for (const value of rows) {
        const card = document.createElement("article");
        card.textContent = value;
        container.append(card);
      }
    });
  }
  for (const container of root.querySelectorAll(".af-records")) {
    const name = container.dataset.list || "";
    render(collection(name), name);
  }
  const reservations = new Map();
  function execute(action) {
    const fields = action.fields.map(get);
    const values = fields.map(field => field.value.trim());
    const op = action.operation;
    if (op === "reserve" || op === "cancel") {
      const key = action.collection || action.fields[0];
      const booked = reservations.get(key);
      if (op === "cancel") {
        if (!booked) return "No active booking";
        reservations.delete(key);
        fields[0].value = "";
        return "Cancelled " + booked;
      }
      if (booked) return "Already booked " + booked + ". Cancel before choosing another time.";
      if (!values[0]) return "Choose an available time";
      reservations.set(key, values[0]);
      return "Booked " + values[0];
    }
    const list = collection(action.collection);
    if (op === "search" || op === "reset") {
      if (op === "reset") fields.forEach(field => field.value = "");
      const rows = op === "reset" ? list :
        list.filter(row => values.every(v => row.toLowerCase().includes(v.toLowerCase())));
      render(rows, action.collection);
      return rows.length + (rows.length === 1 ? " result: " : " results: ") + rows.join(", ");
    }
    if (values.includes("")) {
      fields[values.indexOf("")].focus();
      return "Complete all fields";
    }
    if (["sum", "product", "average", "minimum", "maximum", "range"].includes(op)) {
      const numbers = values.map(Number);
      if (!numbers.every(Number.isFinite)) return "Enter valid numbers";
      if (op === "minimum") return String(Number(Math.min(...numbers).toFixed(2)));
      if (op === "maximum") return String(Number(Math.max(...numbers).toFixed(2)));
      const total = numbers.reduce((a,b) => op === "product" ? a*b : a+b);
      const result = op === "range" ? Math.max(...numbers) - Math.min(...numbers)
        : op === "average" ? total / numbers.length : total;
      return Number.isFinite(result) ? String(Number(result.toFixed(2))) : "Result out of range";
    }
    let row = values.join(" · ");
    const hasKey = record => {
      const separator = record.includes(" · ") ? " · " : ",";
      return record.split(separator, 1)[0].trim().toLowerCase() === values[0].toLowerCase();
    };
    if (op === "add") {
      if (action.unique_key && list.some(hasKey)) return "Already exists";
      list.unshift(row);
    } else {
      const matches = list.filter(hasKey);
      if (!matches.length) return "No matching record";
      if (matches.length > 1) return "Multiple matches. Use a unique key";
      const index = list.indexOf(matches[0]);
      if (op === "delete") row = list.splice(index, 1)[0];
      else list[index] = row;
    }
    render(list, action.collection);
    return ({add:"Saved ", update:"Updated ", delete:"Deleted "})[op] + row;
  }
  for (const [key, action] of Object.entries(config.actions)) {
    get(key).onclick = () => {
      const output = get(action.result);
      output.textContent = execute(action);
      output.scrollIntoView({block:"nearest"});
    };
  }
  window.preview = {get, navigate, records, render, renderInto, config, collection};
})();
