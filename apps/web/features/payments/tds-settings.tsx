"use client";
import * as React from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ContextHelp } from "@/components/ui/context-help";
import { DashboardPanel } from "@/features/dashboard/dashboard-ui";
import { formatRate, percentToBps } from "@/lib/payroll";
import { finance, message, selectClass, type FinanceSchema, type Line } from "./finance-client";

type Settings = FinanceSchema["TdsSettings"];
type Category = FinanceSchema["TdsCategoryRate"]["category"];

const LABELS: Record<Category, string> = {
  commission: "Agent commission",
  cashback: "Fee cashback",
  referral_bonus: "Referral bonus",
  contest_reward: "Agent contest prize",
};

function RateRow({
  line,
  category,
  bps,
  onSaved,
}: {
  line: Line;
  category: Category;
  bps: number;
  onSaved: (text: string) => void;
}) {
  const [text, setText] = React.useState(formatRate(bps));
  const [busy, setBusy] = React.useState(false);
  const next = percentToBps(text);
  async function save() {
    if (next === null) return;
    setBusy(true);
    try {
      await finance(`/tds/rates/${category}?line=${line}`, {
        method: "PUT",
        body: { rate_bps: next },
      });
      onSaved(`${LABELS[category]} TDS saved.`);
    } catch (error) {
      onSaved(message(error));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="flex flex-wrap items-end gap-2">
      <label className="grid gap-1 text-sm">
        {LABELS[category]} TDS (%)
        <Input
          type="number"
          inputMode="decimal"
          min="0"
          max="100"
          step=".01"
          value={text}
          aria-invalid={next === null}
          onChange={(e) => setText(e.target.value)}
        />
      </label>
      <Button
        size="sm"
        variant="outline"
        disabled={busy || next === null || next === bps}
        onClick={() => void save()}
      >
        Save rate
      </Button>
    </div>
  );
}

/** Department TDS defaults and per-person overrides for Agent and Client payouts (CS-034). */
export function TdsSettingsPanel({ line }: { line: Line }) {
  const [settings, setSettings] = React.useState<Settings>();
  const [people, setPeople] = React.useState<FinanceSchema["BeneficiaryRead"][]>([]);
  const [person, setPerson] = React.useState("");
  const [rate, setRate] = React.useState("");
  const [note, setNote] = React.useState("");
  const [gstPerson, setGstPerson] = React.useState("");
  const [gstRate, setGstRate] = React.useState("");
  const [gstNote, setGstNote] = React.useState("");
  const [feedback, setFeedback] = React.useState("");
  const [revision, setRevision] = React.useState(0);
  React.useEffect(() => {
    let live = true;
    Promise.all([
      finance<Settings>(`/tds?line=${line}`),
      finance<FinanceSchema["BeneficiaryRead"][]>(`/beneficiaries?line=${line}`),
    ])
      .then(([value, beneficiaries]) => {
        if (!live) return;
        setSettings(value);
        setPeople(beneficiaries);
      })
      .catch((error) => {
        if (live) setFeedback(message(error));
      });
    return () => {
      live = false;
    };
  }, [line, revision]);
  const done = (text: string) => {
    setFeedback(text);
    setRevision((value) => value + 1);
  };
  async function saveOverride(userId: string, bps: number | null, reason: string) {
    try {
      await finance(`/tds/overrides/${userId}?line=${line}`, {
        method: "PUT",
        body: { rate_bps: bps, note: reason },
      });
      setPerson("");
      setRate("");
      setNote("");
      done(bps === null ? "Override removed." : "Override saved.");
    } catch (error) {
      setFeedback(message(error));
    }
  }
  async function saveGst(userId: string, bps: number | null, reason: string) {
    try {
      await finance(`/gst/${userId}?line=${line}`, {
        method: "PUT",
        body: { rate_bps: bps, note: reason },
      });
      setGstPerson("");
      setGstRate("");
      setGstNote("");
      done(bps === null ? "GST rate removed." : "GST rate saved.");
    } catch (error) {
      setFeedback(message(error));
    }
  }
  const overrideBps = percentToBps(rate);
  const gstBps = percentToBps(gstRate);
  const gstRates = settings?.gst_rates ?? [];
  return (
    <DashboardPanel
      id="tds-settings"
      title="TDS for Agents and Clients"
      action={
        <ContextHelp label="TDS and GST settings">
          Finance sets the default withholding rates and any individual exceptions. The payment
          review shows the deductions and the amount the recipient will receive.
        </ContextHelp>
      }
      description="Agent and Client payments pay the Net Income: Gross Income minus TDS at these rates and any GST set for the person. Rates are entered by Finance; confirm them with your accountant."
    >
      {!settings && !feedback && <p role="status">Loading TDS rates…</p>}
      {settings && (
        <div className="space-y-5">
          <div className="grid gap-3 sm:grid-cols-2">
            {settings.rates.map((item) => (
              <RateRow
                key={item.category + item.rate_bps}
                line={line}
                category={item.category}
                bps={item.rate_bps}
                onSaved={done}
              />
            ))}
          </div>
          <section aria-label="Per-person TDS" className="space-y-3">
            <h3 className="font-semibold">Per-person rates</h3>
            {settings.overrides.length ? (
              <ul className="divide-y">
                {settings.overrides.map((item) => (
                  <li
                    key={item.user_id}
                    className="flex flex-wrap items-center justify-between gap-2 py-2"
                  >
                    <span>
                      <strong>{item.name}</strong> · {formatRate(item.rate_bps)}% · {item.note}
                    </span>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => void saveOverride(item.user_id, null, "")}
                    >
                      Remove
                    </Button>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-text-secondary">Everyone uses the department rates.</p>
            )}
            <div className="flex flex-wrap items-end gap-2">
              <label className="grid gap-1 text-sm">
                Agent or Client
                <select
                  className={selectClass}
                  value={person}
                  onChange={(e) => setPerson(e.target.value)}
                >
                  <option value="">Choose a recipient</option>
                  {people.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.name}
                    </option>
                  ))}
                </select>
              </label>
              <label className="grid gap-1 text-sm">
                TDS (%)
                <Input
                  type="number"
                  inputMode="decimal"
                  min="0"
                  max="100"
                  step=".01"
                  value={rate}
                  onChange={(e) => setRate(e.target.value)}
                />
              </label>
              <label className="grid gap-1 text-sm">
                Reason
                <Input maxLength={240} value={note} onChange={(e) => setNote(e.target.value)} />
              </label>
              <Button
                size="sm"
                disabled={!person || !rate.trim() || overrideBps === null || !note.trim()}
                onClick={() => void saveOverride(person, overrideBps, note.trim())}
              >
                Save this person&rsquo;s rate
              </Button>
            </div>
          </section>
          <section aria-label="Per-person GST" className="space-y-3">
            <h3 className="font-semibold">GST per person</h3>
            <p className="text-sm text-text-secondary">
              GST is withheld from the Gross Income alongside TDS, at 0% unless you set a rate.
              A new rate applies only to payments authorized after it is saved.
            </p>
            {gstRates.length ? (
              <ul className="divide-y">
                {gstRates.map((item) => (
                  <li
                    key={item.user_id}
                    className="flex flex-wrap items-center justify-between gap-2 py-2"
                  >
                    <span>
                      <strong>{item.name}</strong> · GST {formatRate(item.rate_bps)}% · {item.note}
                    </span>
                    <Button
                      size="sm"
                      variant="outline"
                      aria-label={`Remove GST for ${item.name}`}
                      onClick={() => void saveGst(item.user_id, null, "")}
                    >
                      Remove
                    </Button>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-text-secondary">No one has a GST rate.</p>
            )}
            <div className="flex flex-wrap items-end gap-2">
              <label className="grid gap-1 text-sm">
                Agent or Client
                <select
                  className={selectClass}
                  value={gstPerson}
                  onChange={(e) => setGstPerson(e.target.value)}
                >
                  <option value="">Choose a recipient</option>
                  {people.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.name}
                    </option>
                  ))}
                </select>
              </label>
              <label className="grid gap-1 text-sm">
                GST (%)
                <Input
                  type="number"
                  inputMode="decimal"
                  min="0"
                  max="100"
                  step=".01"
                  value={gstRate}
                  aria-invalid={gstBps === null}
                  onChange={(e) => setGstRate(e.target.value)}
                />
              </label>
              <label className="grid gap-1 text-sm">
                Reason
                <Input
                  maxLength={240}
                  value={gstNote}
                  onChange={(e) => setGstNote(e.target.value)}
                />
              </label>
              <Button
                size="sm"
                disabled={!gstPerson || !gstRate.trim() || gstBps === null || !gstNote.trim()}
                onClick={() => void saveGst(gstPerson, gstBps, gstNote.trim())}
              >
                Save GST rate
              </Button>
            </div>
          </section>
        </div>
      )}
      {feedback && (
        <p role="status" className="mt-3">
          {feedback}
        </p>
      )}
    </DashboardPanel>
  );
}
