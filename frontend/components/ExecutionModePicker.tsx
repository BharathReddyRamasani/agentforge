import type { ExecutionMode } from "@/types";

const descriptions = {
  auto: "AgentForge chooses for each task and can use OpenCode for repairs.",
  standard: "Use AgentForge’s native coding tools throughout.",
  advanced: "Use OpenCode for code changes and repairs. Requires an enabled worker and may use more API calls.",
};

export function ExecutionModePicker({ value, onChange, disabled }: {
  value: ExecutionMode;
  onChange: (value: ExecutionMode) => void;
  disabled: boolean;
}) {
  return (
    <label className="block max-w-sm text-sm font-medium text-slate-700">
      Engineering mode
      <select
        className="mt-1 block w-full rounded-lg border border-slate-300 bg-white p-2 text-sm text-slate-900"
        value={value} disabled={disabled}
        onChange={event => onChange(event.target.value as ExecutionMode)}
      >
        <option value="auto">Auto (recommended)</option>
        <option value="standard">Standard</option>
        <option value="advanced">Advanced</option>
      </select>
      <span className="mt-1 block text-xs font-normal text-slate-500">{descriptions[value]}</span>
    </label>
  );
}
