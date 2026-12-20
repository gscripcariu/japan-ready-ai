"use client";
import { useMemo, useState } from "react";
import { Empty, Icon, Panel } from "@/components/ui";
import { addBusinessDays, shortName } from "@/lib/format";
import type { FollowUpChannel, FollowUpStep } from "@/lib/types";
import type { Ctx } from "./shared";

const CHANNEL: Record<FollowUpChannel, { icon: string; label: string }> = {
  email: { icon: "mail", label: "E-mail" },
  phone: { icon: "phone", label: "Phone" },
  sample: { icon: "box", label: "Samples" },
  meeting: { icon: "users", label: "Meeting" },
  trade_fair: { icon: "flag", label: "Trade fair" },
  other: { icon: "info", label: "Other" },
};

export function FollowupTab({ ctx }: { ctx: Ctx }) {
  const plan = ctx.ws.followup;
  const [who, setWho] = useState<string>("all");
  const prospects = useMemo(() => {
    const m = new Map<string, string>();
    for (const s of plan?.steps ?? []) m.set(s.prospect_id, s.prospect_name);
    return [...m.entries()];
  }, [plan]);
  const groups = useMemo(() => {
    const g = new Map<number, FollowUpStep[]>();
    for (const s of plan?.steps ?? []) {
      if (who !== "all" && s.prospect_id !== who) continue;
      g.set(s.due_in_business_days, [...(g.get(s.due_in_business_days) ?? []), s]);
    }
    return [...g.entries()].sort((a, b) => a[0] - b[0]);
  }, [plan, who]);

  if (!plan) return <Empty title="No follow-up plan yet" icon="calendar">The Follow-up Planner runs after the proposals are drafted.</Empty>;
  const today = new Date();

  return (
    <div className="grid min-w-0 gap-6 lg:grid-cols-[minmax(0,1.7fr)_minmax(0,1fr)]">
      <Panel eyebrow="Cadence · business days" title="Follow-up timeline"
        right={
          <label className="flex items-center gap-2 text-[13px]">
            <span className="text-[var(--ink-3)]">Prospect</span>
            <select className="input min-h-0 w-auto py-1.5 text-[13px]" value={who} onChange={(e) => setWho(e.target.value)}>
              <option value="all">All ({prospects.length})</option>
              {prospects.map(([id, name]) => <option key={id} value={id}>{shortName(name)}</option>)}
            </select>
          </label>
        }>
        <p className="mb-5 text-[12.5px] text-[var(--ink-3)]">Day 0 is the day you send an approved letter. Dates below assume you send today and skip weekends; Japanese public holidays are not included.</p>
        <ol className="relative">
          {groups.map(([day, steps], gi) => {
            const date = addBusinessDays(today, day);
            return (
              <li key={day} className="relative grid grid-cols-[4.5rem_minmax(0,1fr)] gap-4 pb-6 last:pb-0 sm:grid-cols-[6rem_minmax(0,1fr)]">
                {gi < groups.length - 1 && <span className="absolute left-[calc(4.5rem+7px)] top-4 h-full w-px bg-[var(--line-2)] sm:left-[calc(6rem+7px)]" aria-hidden="true" />}
                <div className="pt-0.5 text-right">
                  <div className="font-display num text-[22px] leading-none">{day === 0 ? "Day 0" : `+${day}`}</div>
                  <div className="mt-1 text-[11.5px] text-[var(--ink-3)]">{date.toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" })}</div>
                </div>
                <div className="relative min-w-0 pl-6">
                  <span className={`absolute left-0 top-1 h-[15px] w-[15px] rounded-full border-2 ${day === 0 ? "border-[var(--shu)] bg-[var(--shu)]" : "border-[var(--ink)] bg-[var(--card)]"}`} aria-hidden="true" />
                  <ul className="space-y-2">
                    {steps.map((s, i) => (
                      <li key={i} className="rounded-lg border border-[var(--line)] bg-[var(--card)] p-3">
                        <div className="flex flex-wrap items-center gap-2 text-[12px]">
                          <span className="inline-flex items-center gap-1 rounded-full bg-[var(--paper-2)] px-2 py-0.5 font-medium text-[var(--ink-2)]"><Icon name={CHANNEL[s.channel].icon} size={12} />{CHANNEL[s.channel].label}</span>
                          <button className="link font-medium" onClick={() => ctx.go("buyers", { p: s.prospect_id })}>{shortName(s.prospect_name)}</button>
                        </div>
                        <p className="mt-1.5 text-[13.5px] leading-snug">{s.step}</p>
                        {s.note && <p className="mt-1 text-[12px] text-[var(--ink-3)]">{s.note}</p>}
                      </li>
                    ))}
                  </ul>
                </div>
              </li>
            );
          })}
        </ol>
      </Panel>
      <div className="space-y-6">
        <Panel eyebrow="Principles" title="How Japanese buyers expect follow-up">
          <ul className="space-y-2.5">
            {plan.principles.map((p) => <li key={p} className="flex gap-2.5 text-[13.5px] leading-snug"><span className="jp text-[var(--shu)]">・</span>{p}</li>)}
          </ul>
        </Panel>
        <Panel eyebrow="Summary" title="At a glance">
          <dl className="grid grid-cols-2 gap-3 text-[13px]">
            <div className="rounded-lg bg-[var(--paper-2)] p-3"><dt className="text-[var(--ink-3)]">Steps</dt><dd className="font-display num mt-1 text-[22px]">{plan.steps.length}</dd></div>
            <div className="rounded-lg bg-[var(--paper-2)] p-3"><dt className="text-[var(--ink-3)]">Horizon</dt><dd className="font-display num mt-1 text-[22px]">{Math.max(0, ...plan.steps.map((s) => s.due_in_business_days))} <span className="text-[13px]">days</span></dd></div>
          </dl>
        </Panel>
      </div>
    </div>
  );
}
