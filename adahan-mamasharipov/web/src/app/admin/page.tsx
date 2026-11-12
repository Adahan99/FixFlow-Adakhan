"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  Boxes,
  CalendarCheck,
  FileText,
  History,
  Plus,
  RefreshCw,
  Settings,
  ShieldAlert,
  Users,
} from "lucide-react";
import { apiRequest } from "@/lib/api";

interface InventoryItem {
  id: string;
  code: string;
  name: string;
  unit: string;
  quantity: number;
  reorder_threshold: number;
  price_tyiyn: number;
  is_low_stock?: boolean;
}

interface MaintenancePlan {
  id: string;
  title: string;
  priority: string;
  recurrence: string;
  first_date: string;
  is_active: boolean;
}

interface AuditEvent {
  id: string;
  action: string;
  target_type: string;
  target_id: string;
  timestamp: string;
}

export default function AdminConsolePage() {
  const [activeTab, setActiveTab] = useState<"inventory" | "pm" | "audit" | "settings">("inventory");

  // Inventory state
  const [items, setItems] = useState<InventoryItem[]>([]);
  const [loadingItems, setLoadingItems] = useState(false);
  const [restockItemId, setRestockItemId] = useState<string | null>(null);
  const [restockQty, setRestockQty] = useState(10);
  const [restockReason, setRestockReason] = useState("Supplier delivery");

  // PM state
  const [pmPlans, setPmPlans] = useState<MaintenancePlan[]>([]);
  const [generatingPm, setGeneratingPm] = useState(false);

  // Audit state
  const [auditEvents, setAuditEvents] = useState<AuditEvent[]>([]);

  useEffect(() => {
    if (activeTab === "inventory") {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- legacy screen, rebuilt in the web phase
      setLoadingItems(true);
      apiRequest<InventoryItem[]>("/inventory")
        .then((data) => setItems(data || []))
        .catch(() => setItems([]))
        .finally(() => setLoadingItems(false));
    } else if (activeTab === "pm") {
      apiRequest<MaintenancePlan[]>("/maintenance")
        .then((data) => setPmPlans(data || []))
        .catch(() => setPmPlans([]));
    } else if (activeTab === "audit") {
      apiRequest<AuditEvent[]>("/audit")
        .then((data) => setAuditEvents(data || []))
        .catch(() => setAuditEvents([]));
    }
  }, [activeTab]);

  const handleRestock = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!restockItemId) return;

    try {
      await apiRequest(`/inventory/${restockItemId}/restock`, {
        method: "POST",
        body: JSON.stringify({
          quantity: restockQty,
          reason: restockReason,
        }),
      });

      setRestockItemId(null);
      // Reload inventory
      const updated = await apiRequest<InventoryItem[]>("/inventory");
      setItems(updated || []);
    } catch (err: unknown) {
      alert(err instanceof Error ? err.message : "Restock failed");
    }
  };

  const triggerPmGeneration = async () => {
    setGeneratingPm(true);
    try {
      const generated = await apiRequest<Array<{ id: string }>>("/maintenance/generate", {
        method: "POST",
        body: JSON.stringify({}),
      });
      alert(`Preventive Maintenance check complete! Generated ${generated.length} scheduled request(s).`);
    } catch (err: unknown) {
      alert(err instanceof Error ? err.message : "Generation failed");
    } finally {
      setGeneratingPm(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col">
      {/* Header */}
      <header className="bg-white border-b border-slate-200 px-6 py-4 flex justify-between items-center">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Administrator Console</h1>
          <p className="text-sm text-slate-500">Warehouse stock, maintenance plans, audit logs (WEB-04)</p>
        </div>
        <Link
          href="/"
          className="text-xs text-slate-500 hover:text-slate-800 border border-slate-200 px-3 py-1.5 rounded-lg"
        >
          Exit Console
        </Link>
      </header>

      {/* Tabs */}
      <div className="max-w-7xl w-full mx-auto p-6 flex-1 flex flex-col">
        <div className="flex border-b border-slate-200 gap-6 mb-6">
          <button
            onClick={() => setActiveTab("inventory")}
            className={`pb-3 text-sm font-semibold flex items-center gap-2 border-b-2 transition ${
              activeTab === "inventory"
                ? "border-indigo-600 text-indigo-600"
                : "border-transparent text-slate-500 hover:text-slate-700"
            }`}
          >
            <Boxes className="w-4 h-4" /> Warehouse & Stock (INV)
          </button>
          <button
            onClick={() => setActiveTab("pm")}
            className={`pb-3 text-sm font-semibold flex items-center gap-2 border-b-2 transition ${
              activeTab === "pm"
                ? "border-indigo-600 text-indigo-600"
                : "border-transparent text-slate-500 hover:text-slate-700"
            }`}
          >
            <CalendarCheck className="w-4 h-4" /> Maintenance Plans (PM)
          </button>
          <button
            onClick={() => setActiveTab("audit")}
            className={`pb-3 text-sm font-semibold flex items-center gap-2 border-b-2 transition ${
              activeTab === "audit"
                ? "border-indigo-600 text-indigo-600"
                : "border-transparent text-slate-500 hover:text-slate-700"
            }`}
          >
            <History className="w-4 h-4" /> Audit Trail (ORG-05)
          </button>
        </div>

        {/* Tab 1: Inventory */}
        {activeTab === "inventory" && (
          <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden flex-1">
            <div className="p-4 border-b border-slate-200 flex justify-between items-center bg-slate-50/50">
              <h2 className="text-sm font-bold text-slate-800">Inventory Items ({items.length})</h2>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="bg-slate-50 text-slate-600 text-xs font-semibold uppercase border-b border-slate-200">
                  <tr>
                    <th className="px-6 py-3">Code / Item</th>
                    <th className="px-6 py-3">Unit</th>
                    <th className="px-6 py-3">Quantity</th>
                    <th className="px-6 py-3">Threshold</th>
                    <th className="px-6 py-3">Price (KGS)</th>
                    <th className="px-6 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200">
                  {items.map((item) => (
                    <tr key={item.id} className="hover:bg-slate-50">
                      <td className="px-6 py-4 font-semibold text-slate-900">
                        {item.name}
                        <div className="text-xs text-slate-400">[{item.code}]</div>
                      </td>
                      <td className="px-6 py-4 text-slate-600">{item.unit}</td>
                      <td className="px-6 py-4 font-mono font-medium">
                        {item.quantity <= item.reorder_threshold ? (
                          <span className="inline-flex items-center gap-1 text-red-600 font-bold bg-red-50 px-2 py-0.5 rounded">
                            <ShieldAlert className="w-3.5 h-3.5" /> {item.quantity} (Low)
                          </span>
                        ) : (
                          <span>{item.quantity}</span>
                        )}
                      </td>
                      <td className="px-6 py-4 text-slate-500 font-mono">{item.reorder_threshold}</td>
                      <td className="px-6 py-4 font-mono font-semibold text-slate-800">
                        {(item.price_tyiyn / 100).toFixed(2)} KGS
                      </td>
                      <td className="px-6 py-4 text-right">
                        <button
                          onClick={() => setRestockItemId(item.id)}
                          className="px-3 py-1 bg-indigo-50 text-indigo-700 hover:bg-indigo-100 border border-indigo-200 rounded text-xs font-medium"
                        >
                          + Restock
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* Tab 2: PM Plans */}
        {activeTab === "pm" && (
          <div className="space-y-4">
            <div className="flex justify-between items-center">
              <p className="text-sm text-slate-600">
                Recurring preventive maintenance generates tickets automatically (PM-01..05)
              </p>
              <button
                onClick={triggerPmGeneration}
                disabled={generatingPm}
                className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-lg text-sm font-medium flex items-center gap-2 shadow-sm"
              >
                <RefreshCw className={`w-4 h-4 ${generatingPm ? "animate-spin" : ""}`} />
                {generatingPm ? "Generating..." : "Run PM Generator Now"}
              </button>
            </div>

            <div className="grid gap-4">
              {pmPlans.map((p) => (
                <div key={p.id} className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm flex justify-between items-center">
                  <div>
                    <h3 className="font-bold text-slate-900">{p.title}</h3>
                    <div className="flex gap-4 text-xs text-slate-500 mt-1">
                      <span>Recurrence: <b>{p.recurrence}</b></span>
                      <span>First Date: <b>{p.first_date}</b></span>
                      <span>Priority: <b>{p.priority}</b></span>
                    </div>
                  </div>
                  <div>
                    <span className="px-2.5 py-1 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
                      Active
                    </span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Tab 3: Audit Trail */}
        {activeTab === "audit" && (
          <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden flex-1">
            <div className="p-4 border-b border-slate-200 bg-slate-50/50">
              <h2 className="text-sm font-bold text-slate-800">Immutable Audit Stream (ORG-05)</h2>
            </div>
            <div className="divide-y divide-slate-100">
              {auditEvents.map((a) => (
                <div key={a.id} className="p-4 hover:bg-slate-50 transition flex justify-between items-center text-sm">
                  <div>
                    <span className="font-mono text-xs font-bold text-indigo-700 bg-indigo-50 px-2 py-0.5 rounded mr-2">
                      {a.action}
                    </span>
                    <span className="text-slate-600">
                      Target: {a.target_type} (#{a.target_id.slice(0, 8)})
                    </span>
                  </div>
                  <span className="text-xs text-slate-400">
                    {new Date(a.timestamp).toLocaleString()}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Restock Modal */}
      {restockItemId && (
        <div className="fixed inset-0 bg-black/40 backdrop-blur-sm flex items-center justify-center p-4 z-50">
          <div className="bg-white rounded-xl shadow-xl max-w-sm w-full p-6">
            <h3 className="text-lg font-bold text-slate-900 mb-4">Restock Inventory Item</h3>
            <form onSubmit={handleRestock} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Quantity to Add</label>
                <input
                  type="number"
                  min="1"
                  required
                  value={restockQty}
                  onChange={(e) => setRestockQty(parseInt(e.target.value) || 1)}
                  className="w-full px-3 py-2 border rounded-lg text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Reason / Supplier Invoice</label>
                <input
                  type="text"
                  required
                  value={restockReason}
                  onChange={(e) => setRestockReason(e.target.value)}
                  className="w-full px-3 py-2 border rounded-lg text-sm"
                />
              </div>
              <div className="pt-3 border-t flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setRestockItemId(null)}
                  className="px-4 py-2 border rounded-lg text-sm text-slate-600"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-lg text-sm font-medium"
                >
                  Confirm Restock
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}

