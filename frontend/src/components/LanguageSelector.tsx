import { LANGUAGES } from "../types";

interface Props {
  value: string;
  onChange: (lang: string) => void;
  label: string;
}

export function LanguageSelector({ value, onChange, label }: Props) {
  return (
    <div className="language-selector">
      <label>{label}</label>
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        {LANGUAGES.map((lang) => (
          <option key={lang.id} value={lang.id}>
            {lang.label}
          </option>
        ))}
      </select>
    </div>
  );
}
