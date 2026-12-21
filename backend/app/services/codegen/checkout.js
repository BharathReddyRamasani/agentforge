(() => {
  "use strict";
  const {get, records, render, config} = window.preview;
  const {bindings, initial} = config.checkout;
  const active = new Map(initial.map(row => [row[0].toLowerCase(), row]));
  const available = new Map(config.checkout.available.map(tag => [tag.toLowerCase(), tag]));
  const describe = row => row.slice(0, 2).join(" - ") + " - Checked out" + (row[2] ? " at " + row[2] : "");
  function refresh() {
    records.splice(0, records.length, ...Array.from(active.values(), describe));
    render([...records, ...Array.from(available.values(), tag => tag + " - Available")]);
  }
  for (const [op, action] of Object.entries(bindings)) {
    get(action.button).onclick = () => {
      const values = action.fields.map(id => get(id).value.trim());
      const key = values[0].toLowerCase();
      const row = active.get(key);
      const result = get(action.result);
      let message;
      if (values.includes("")) {
        message = "Complete all fields";
        get(action.fields[values.indexOf("")]).focus();
      } else if (op === "checkout") {
        if (row) {
          message = "Already exists " + values.join(" ") + ". Current borrower: " + row[1];
        } else {
          available.delete(key);
          active.set(key, [...values, new Date().toISOString()]);
          message = "Saved " + values.join(" ");
        }
      } else if (op === "lookup") {
        message = row ? describe(row) : available.has(key) ? "0 results for active loans. " + available.get(key) + " - Available" : "0 results";
      } else if (row) {
        active.delete(key);
        available.set(key, row[0]);
        message = "Deleted " + row.join(" ") + " · Available";
      } else {
        message = "No active checkout";
      }
      for (const binding of Object.values(bindings)) get(binding.result).textContent = "";
      result.textContent = message;
      refresh();
      result.scrollIntoView({block:"nearest"});
    };
  }
  refresh();
})();