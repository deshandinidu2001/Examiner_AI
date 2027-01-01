"use client";

import { useCallback, useEffect, useState, type FormEvent, type ReactNode } from "react";
import { Check, CreditCard, ReceiptText } from "lucide-react";
import type { Language } from "../lib/api";
import { examRequest } from "../lib/exam";
import { Sketch } from "./choice";

type Billing = { plan: "free" | "plus"; allowance: number; used: number; remaining: number;
  paid_through: string | null; cancel_at_end: boolean; monthly_lkr: number | null; sandbox: boolean;
  receipts: { id: string; amount: string; paid_at: string }[] };
type Checkout = { action: string; fields: Record<string, string> };

const copy = {
  en: { title: "My subscription", remaining: "Grading credits left this month", free: "Free", next: "Paid access through",
    benefits: ["More handwritten answer feedback", "Personalized Exam Sprint", "Weekly timed mocks", "Subject skill packs", "Weekly progress report", "Offline revision packs"],
    interval: "per month", unavailable: "Checkout is currently unavailable.", upgrade: "Continue to checkout",
    sandbox: "Payment test mode", renews: "Renews monthly until cancelled", receipts: "Receipts", noReceipts: "No receipts yet",
    first_name: "First name", last_name: "Last name", phone: "Phone number", address: "Billing address", city: "City",
    official: "Open PayHere", cancel: "Cancel renewal", confirm: "Confirm cancellation", stop: "Keep subscription",
    cancelText: "Plus stays active through the paid access date. Future renewal payments will stop.", cancelled: "Renewal cancelled",
    failed: "The request couldn’t finish. Try again.", loading: "Loading subscription…", returned: "Payment confirmation can take a moment.", refresh: "Refresh status" },
  si: { title: "මගේ දායකත්වය", remaining: "මේ මාසයේ ඉතිරි ඇගයීම්", free: "නොමිලේ", next: "ගෙවා ඇති අවසන් දිනය",
    benefits: ["අත් අකුරු පිළිතුරු ඇගයීම්", "පුද්ගලික විභාග සැලැස්ම", "සතිපතා ආදර්ශ පත්‍ර", "විෂය පුහුණුව", "සතිපතා ප්‍රගති වාර්තාව", "නොබැඳි පුනරීක්ෂණ කට්ටල"],
    interval: "මාසයකට", unavailable: "ගෙවීම් දැනට ලබාගත නොහැක.", upgrade: "ගෙවීමට යන්න", sandbox: "ගෙවීම් පරීක්ෂණ ප්‍රකාරය",
    renews: "අවලංගු කරන තුරු මාසිකව අලුත් වේ", receipts: "රිසිට්පත්", noReceipts: "තවම රිසිට්පත් නැත",
    first_name: "මුල් නම", last_name: "අවසන් නම", phone: "දුරකථන අංකය", address: "බිල්පත් ලිපිනය", city: "නගරය",
    official: "PayHere විවෘත කරන්න", cancel: "අලුත් කිරීම නවත්වන්න", confirm: "අවලංගු කිරීම තහවුරු කරන්න", stop: "දායකත්වය තබාගන්න",
    cancelText: "ගෙවා ඇති දිනය දක්වා Plus භාවිත කළ හැකිය. මීළඟ ගෙවීම් නවතී.", cancelled: "අලුත් කිරීම නවතා ඇත",
    failed: "ඉල්ලීම සම්පූර්ණ කළ නොහැක. නැවත උත්සාහ කරන්න.", loading: "දායකත්වය ලබාගනිමින්…",
    returned: "ගෙවීම තහවුරු වීමට මඳ වේලාවක් ගත විය හැකිය.", refresh: "තත්ත්වය යාවත්කාලීන කරන්න" },
};

export function SubscriptionDesk({ language, children }: { language: Language; children?: ReactNode }) {
  const t = copy[language];
  const [data, setData] = useState<Billing>();
  const [form, setForm] = useState<Checkout>();
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [cancel, setCancel] = useState(false);
  const [returned, setReturned] = useState(false);
  const load = useCallback(() => examRequest<Billing>("/billing"), []);
  const currency = new Intl.NumberFormat(language === "si" ? "si-LK" : "en-LK", { style: "currency", currency: "LKR" });
  const date = (value: string) => new Date(value).toLocaleDateString(language === "si" ? "si-LK" : "en-LK");
  useEffect(() => {
    let active = true;
    void load().then(value => {
      if (active) {
        setData(value);
        setReturned(new URLSearchParams(location.search).get("checkout") === "returned");
      }
    }).catch(() => { if (active) setError(t.failed); });
    return () => { active = false; };
  }, [load, t.failed]);

  async function submit(action: "checkout" | "cancel" | "refresh", event?: FormEvent<HTMLFormElement>) {
    event?.preventDefault();
    if (loading) return;
    const fields = event ? Object.fromEntries(new FormData(event.currentTarget)) : undefined;
    setError("");
    setLoading(true);
    try {
      if (action === "checkout") {
        const info = await examRequest<Checkout>("/billing/checkout", "POST", fields);
        if (!["https://sandbox.payhere.lk/pay/checkout", "https://www.payhere.lk/pay/checkout"].includes(info.action)) throw new Error(t.failed);
        setForm(info);
      } else {
        if (action === "cancel") {
          const { api } = await import("../lib/api");
          if (!(await api("/billing/cancel", { method: "POST" })).ok) throw new Error(t.failed);
        }
        setData(await load());
        setCancel(false);
      }
    } catch (failure) { setError(language === "en" && failure instanceof Error ? failure.message : t.failed); }
    finally { setLoading(false); }
  }

  return <section className="staff-content subscription-desk" lang={language}>
    <div className="subscription-hero"><div><h1>{t.title}</h1>
      {data && <p>{data.plan === "plus" ? "Plus" : t.free} · {data.remaining} / {data.allowance} {t.remaining}</p>}</div>
      <Sketch art={15} />
    </div>
    {error && <p role="alert" className="error">{error}</p>}
    {!data && !error && <p role="status">{t.loading}</p>}
    {(returned || error) && <p>{returned && t.returned} <button className="secondary" disabled={loading} onClick={() => void submit("refresh")}>{t.refresh}</button></p>}
    {data && <div className="subscription-grid">
      <section><h2><CreditCard size={20} aria-hidden="true" /> Plus</h2>
        {data.monthly_lkr !== null && <p><strong>{currency.format(data.monthly_lkr)}</strong> {t.interval}</p>}
        <ul className="subscription-benefits">{t.benefits.map(item => <li key={item}><Check size={16} aria-hidden="true" /> {item}</li>)}</ul>
        {data.paid_through && <p>{t.next} <time dateTime={data.paid_through}>{date(data.paid_through)}</time></p>}
        {data.cancel_at_end && <p role="status">{t.cancelled}</p>}
        {data.plan === "plus" && !data.cancel_at_end && (cancel ? <div>
          <p>{t.cancelText}</p><button className="primary" disabled={loading} onClick={() => void submit("cancel")}>{t.confirm}</button> <button className="secondary" onClick={() => setCancel(false)}>{t.stop}</button>
        </div> : <button className="secondary" onClick={() => setCancel(true)}>{t.cancel}</button>)}
        {data.plan === "free" && (data.monthly_lkr === null ? <p>{t.unavailable}</p> : form
          ? <form action={form.action} method="post">{Object.entries(form.fields).map(([name, value]) => <input key={name} type="hidden" name={name} value={value} />)}
            <button className="primary">{t.official}</button></form>
          : <details><summary>{t.upgrade}</summary><form className="tuition-form" onSubmit={event => void submit("checkout", event)}>
            {(["first_name", "last_name", "phone", "address", "city"] as const).map(name => <label key={name}>{t[name]}
              <input name={name} type={name === "phone" ? "tel" : "text"} required maxLength={name === "address" ? 180 : 80} />
            </label>)}
            <p>{data.sandbox ? t.sandbox : t.renews}</p><button className="primary" disabled={loading}>{t.upgrade}</button>
          </form></details>)}
      </section>
      <section><h2><ReceiptText size={20} aria-hidden="true" /> {t.receipts}</h2>
        {data.receipts.length === 0 ? <p>{t.noReceipts}</p> : <ul>{data.receipts.map(item => <li key={item.id}>
          <time dateTime={item.paid_at}>{date(item.paid_at)}</time> <strong>{currency.format(Number(item.amount))}</strong> <code>{item.id}</code>
        </li>)}</ul>}
      </section>
    </div>}
    {children}
  </section>;
}
