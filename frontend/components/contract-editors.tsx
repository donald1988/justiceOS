"use client";

import { ArrowDown, ArrowUp, Plus, Trash2 } from "lucide-react";

import {
  newSectionId,
  type ContractSection,
  type ContractVariable,
  type VariableType,
} from "@/lib/contracts";
import { useI18n } from "@/lib/i18n";

const TYPES: VariableType[] = ["text", "textarea", "date", "money", "number"];

/** Edit, add, remove and reorder sections. Fields are inserted as {{key}} in the text. */
export function SectionsEditor({
  sections,
  onChange,
  fields,
}: {
  sections: ContractSection[];
  onChange: (sections: ContractSection[]) => void;
  fields: { key: string; label: string }[];
}) {
  const { t } = useI18n();
  const update = (index: number, patch: Partial<ContractSection>) =>
    onChange(sections.map((section, i) => (i === index ? { ...section, ...patch } : section)));
  const move = (index: number, delta: number) => {
    const next = [...sections];
    const [item] = next.splice(index, 1);
    next.splice(index + delta, 0, item);
    onChange(next);
  };
  const insertField = (index: number, key: string) =>
    update(index, { body: `${sections[index].body}${sections[index].body ? " " : ""}{{${key}}}` });

  return (
    <div className="sections-editor">
      {sections.map((section, index) => (
        <div className="section-card" key={section.id}>
          <div className="section-card-head">
            <span className="section-number">{index + 1}</span>
            <input
              aria-label={t("ct.section.heading")}
              className="text-input"
              onChange={(event) => update(index, { heading: event.target.value })}
              placeholder={t("ct.section.heading")}
              value={section.heading}
            />
            <button
              aria-label={t("ct.section.up")}
              className="icon-button"
              disabled={index === 0}
              onClick={() => move(index, -1)}
              type="button"
            >
              <ArrowUp size={14} />
            </button>
            <button
              aria-label={t("ct.section.down")}
              className="icon-button"
              disabled={index === sections.length - 1}
              onClick={() => move(index, 1)}
              type="button"
            >
              <ArrowDown size={14} />
            </button>
            <button
              aria-label={t("ct.section.remove")}
              className="icon-button danger"
              disabled={sections.length === 1}
              onClick={() => onChange(sections.filter((_, i) => i !== index))}
              type="button"
            >
              <Trash2 size={14} />
            </button>
          </div>
          <textarea
            aria-label={t("ct.section.body")}
            className="text-input"
            onChange={(event) => update(index, { body: event.target.value })}
            rows={Math.min(12, Math.max(3, section.body.split("\n").length + 1))}
            value={section.body}
          />
          {fields.length > 0 && (
            <select
              aria-label={t("ct.section.insertField")}
              className="text-input field-insert"
              onChange={(event) => {
                if (event.target.value) insertField(index, event.target.value);
                event.target.value = "";
              }}
              value=""
            >
              <option value="">{t("ct.section.insertField")}</option>
              {fields.map((field) => (
                <option key={field.key} value={field.key}>
                  {field.label} — {`{{${field.key}}}`}
                </option>
              ))}
            </select>
          )}
        </div>
      ))}
      <button
        className="small-button"
        onClick={() => onChange([...sections, { id: newSectionId(), heading: "", body: "" }])}
        type="button"
      >
        <Plus size={13} aria-hidden="true" /> {t("ct.section.add")}
      </button>
    </div>
  );
}

/** The template's own fill-in fields (fees, dates, scope...). */
export function VariablesEditor({
  variables,
  onChange,
}: {
  variables: ContractVariable[];
  onChange: (variables: ContractVariable[]) => void;
}) {
  const { t } = useI18n();
  const update = (index: number, patch: Partial<ContractVariable>) =>
    onChange(variables.map((variable, i) => (i === index ? { ...variable, ...patch } : variable)));

  return (
    <div className="variables-editor">
      {variables.map((variable, index) => (
        <div className="variable-row" key={index}>
          <input
            aria-label={t("ct.field.label")}
            className="text-input"
            onChange={(event) => {
              const label = event.target.value;
              const auto = !variable.key || variable.key === slug(variable.label);
              update(index, { label, ...(auto ? { key: slug(label) } : {}) });
            }}
            placeholder={t("ct.field.label")}
            value={variable.label}
          />
          <input
            aria-label={t("ct.field.key")}
            className="text-input variable-key"
            onChange={(event) => update(index, { key: slug(event.target.value) })}
            placeholder="hourly_rate"
            value={variable.key}
          />
          <select
            aria-label={t("ct.field.type")}
            className="text-input"
            onChange={(event) => update(index, { type: event.target.value as VariableType })}
            value={variable.type}
          >
            {TYPES.map((type) => (
              <option key={type} value={type}>
                {t(`ct.type.${type}`)}
              </option>
            ))}
          </select>
          <button
            aria-label={t("ct.field.remove")}
            className="icon-button danger"
            onClick={() => onChange(variables.filter((_, i) => i !== index))}
            type="button"
          >
            <Trash2 size={14} />
          </button>
        </div>
      ))}
      <button
        className="small-button"
        onClick={() => onChange([...variables, { key: "", label: "", type: "text", required: true }])}
        type="button"
      >
        <Plus size={13} aria-hidden="true" /> {t("ct.field.add")}
      </button>
    </div>
  );
}

/** Values for each field of a contract, with the right input for its type. */
export function ValuesForm({
  variables,
  values,
  onChange,
}: {
  variables: ContractVariable[];
  values: Record<string, string>;
  onChange: (values: Record<string, string>) => void;
}) {
  return (
    <div className="values-form">
      {variables.map((variable) => {
        const id = `value-${variable.key}`;
        const value = values[variable.key] ?? "";
        const set = (next: string) => onChange({ ...values, [variable.key]: next });
        return (
          <div key={variable.key}>
            <label className="field-label" htmlFor={id}>
              {variable.label}
            </label>
            {variable.type === "textarea" ? (
              <textarea className="text-input" id={id} onChange={(e) => set(e.target.value)} rows={3} value={value} />
            ) : (
              <input
                className="text-input"
                id={id}
                inputMode={variable.type === "number" ? "decimal" : undefined}
                onChange={(e) => set(e.target.value)}
                type={variable.type === "date" ? "date" : "text"}
                value={value}
              />
            )}
          </div>
        );
      })}
    </div>
  );
}

function slug(label: string): string {
  const base = label
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "")
    .slice(0, 40);
  return /^[a-z]/.test(base) ? base : base ? `f_${base}`.slice(0, 40) : "";
}
