import { useEffect, useState } from "react";
import { api, type WebhookEventRow } from "../api";

const badge = (s: string) => 
    s === 'processed' || s === 'verified' ? 'bg-emerald-500/20 text-emerald-400'
    : s === 'duplicate' ? 'bg-slate-600/30 text-slate-300'
    : 'bg-red-500/20 text-red-400'

export default function WebhookEvents({ version }: { version: number }) {
    const [rows, setRows] = useState<WebhookEventRow[]>([]);
    useEffect(() => {
        api.webhookEvents().then(setRows).catch(() => setRows([]));
    }, [version]);
    return (
        <section className='mt-6'>
            <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-slate-400">Webhook Events</h2>
            <div className="overflow-x-auto rounded-lg border border-slate-700">
                <table className="w-full text-left text-sm">
                    <thead className="bg-slate-800 text-xs uppercase text-slate-400">
                        <tr>
                            <th className="px-3 py-2">Received</th>
                            <th className="px-3 py-2">Event</th>
                            <th className="px-3 py-2">Signature</th>
                            <th className="px-3 py-2">Status</th>
                        </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-700 bg-slate-900">
                        {rows.map((r) => (
                            <tr key={r.id}>
                                <td className="whitespace-nowrap px-3 py-2 text-slate-400">{new Date(r.received_at).toLocaleDateString()}</td>
                                <td className="px-3 py-2 font-mono text-xs">{r.event_type}</td>
                                <td className="px-3 py-2"><span className={`rounded px-2 py-0.5 text-xs ${badge(r.signature_status)}`}>{r.signature_status}</span></td>
                                <td className="px-3 py-2"><span className={`rounded px-2 py-0.5 text-xs ${badge(r.status)}`}>{r.status}</span></td>
                            </tr>
                        ))}
                        {rows.length === 0 && <tr><td colSpan={4} className="px-3 py-3 text-slate-500">No webhook deliveries yet.</td></tr>}
                    </tbody>
                </table>
            </div>
        </section>
    )
}