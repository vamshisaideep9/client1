import type { components } from "@contracts/generated/schema";

import { answerEntries } from "@/features/loans/form-answer-entries";

type FormSchema = components["schemas"]["ProductFormDefinition"];

export function FormAnswerSummary({
  schema,
  answers,
}: {
  schema: FormSchema | null | undefined;
  answers: Record<string, string | string[]> | null | undefined;
}) {
  if (!schema || !answers) return null;
  const formKeys = new Set(schema.sections.flatMap((section) => section.fields.map((field) => field.key)));
  return (
    <div className="space-y-4 rounded-xl border border-border bg-muted/25 p-4">
      <h3 className="font-semibold text-text-primary">Submitted application details</h3>
      {schema.sections.map((section) => {
        const entries = answerEntries(section.fields, answers, formKeys);
        if (entries.length === 0) return null;
        return (
          <section key={section.key}>
            <h4 className="text-sm font-medium text-text-primary">{section.title}</h4>
            <dl className="mt-2 grid gap-x-6 gap-y-3 sm:grid-cols-2">
              {entries.map((entry) => (
                <div key={entry.key}>
                  <dt className="text-xs text-text-secondary">{entry.label}</dt>
                  <dd className="mt-0.5 break-words text-sm text-text-primary">{entry.text}</dd>
                </div>
              ))}
            </dl>
          </section>
        );
      })}
    </div>
  );
}
