import type { Language } from "../lib/api";

export type StudyModels = {
  default: string;
  models: { id: string; name: string; available: boolean }[];
};

export type ModelSelection = {
  options?: StudyModels;
  value?: string;
  select: (model: string) => void;
};

const copy = {
  en: { label: "AI model", unavailable: "API key required" },
  si: { label: "AI ආකෘතිය", unavailable: "API යතුර අවශ්‍යයි" },
};

export function ModelPicker({ selection, language }: { selection: ModelSelection; language: Language }) {
  const t = copy[language];
  if (!selection.options) return null;
  return <label className="compact-select model-select">
    <span className="sr-only">{t.label}</span>
    <select value={selection.value ?? selection.options.default}
      onChange={(event) => selection.select(event.target.value)}>
      {selection.options.models.map(({ id, name, available }) =>
        <option key={id} value={id} disabled={!available}>
          {available ? name : `${name} (${t.unavailable})`}
        </option>,
      )}
    </select>
  </label>;
}
