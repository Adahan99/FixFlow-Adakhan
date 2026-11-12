import Link from "next/link";
import { ArrowRight, ShieldCheck, Wrench, Calendar, Building2 } from "lucide-react";

export default function HomePage() {
  return (
    <div className="flex flex-col min-h-screen">
      <header className="border-b bg-white px-6 py-4 flex items-center justify-between shadow-sm">
        <div className="flex items-center gap-2">
          <div className="w-9 h-9 rounded-lg bg-indigo-600 text-white flex items-center justify-center font-bold text-xl">
            F
          </div>
          <span className="font-bold text-xl tracking-tight text-slate-800">FixFlow</span>
        </div>
        <Link
          href="/login"
          className="px-4 py-2 text-sm font-medium text-white bg-indigo-600 rounded-lg hover:bg-indigo-700 transition"
        >
          Sign In
        </Link>
      </header>

      <main className="flex-1 max-w-5xl mx-auto px-6 py-12 flex flex-col justify-center">
        <div className="text-center mb-12">
          <h1 className="text-4xl sm:text-5xl font-extrabold tracking-tight text-slate-900 mb-4">
            Field Service Management Platform
          </h1>
          <p className="text-lg text-slate-600 max-w-2xl mx-auto">
            Unified operations for clients, dispatchers, technicians, and administrators.
            Multi-tenant, offline-first, and resilient.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-sm hover:shadow-md transition">
            <div className="w-12 h-12 bg-blue-100 text-blue-600 rounded-lg flex items-center justify-center mb-4">
              <Building2 className="w-6 h-6" />
            </div>
            <h2 className="text-xl font-bold mb-2 text-slate-800">Customer Portal</h2>
            <p className="text-slate-600 text-sm mb-4">
              Submit maintenance requests, review work estimates, track progress, and inspect completed service photos.
            </p>
            <Link href="/customer" className="inline-flex items-center text-sm font-semibold text-blue-600 hover:text-blue-800">
              Open Portal <ArrowRight className="w-4 h-4 ml-1" />
            </Link>
          </div>

          <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-sm hover:shadow-md transition">
            <div className="w-12 h-12 bg-amber-100 text-amber-600 rounded-lg flex items-center justify-center mb-4">
              <Calendar className="w-6 h-6" />
            </div>
            <h2 className="text-xl font-bold mb-2 text-slate-800">Dispatcher Desk</h2>
            <p className="text-slate-600 text-sm mb-4">
              Triage requests, verify technician availability & skills, schedule visits, and monitor SLA deadlines.
            </p>
            <Link href="/dispatcher" className="inline-flex items-center text-sm font-semibold text-amber-600 hover:text-amber-800">
              Open Dispatcher <ArrowRight className="w-4 h-4 ml-1" />
            </Link>
          </div>

          <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-sm hover:shadow-md transition">
            <div className="w-12 h-12 bg-emerald-100 text-emerald-600 rounded-lg flex items-center justify-center mb-4">
              <ShieldCheck className="w-6 h-6" />
            </div>
            <h2 className="text-xl font-bold mb-2 text-slate-800">Administrator Console</h2>
            <p className="text-slate-600 text-sm mb-4">
              Manage organization settings, inventory stocks, recurring maintenance plans, SLA reports, and audit logs.
            </p>
            <Link href="/admin" className="inline-flex items-center text-sm font-semibold text-emerald-600 hover:text-emerald-800">
              Open Console <ArrowRight className="w-4 h-4 ml-1" />
            </Link>
          </div>
        </div>
      </main>

      <footer className="border-t bg-white px-6 py-4 text-center text-sm text-slate-500">
        FixFlow v2.0 · Multi-Tenant Field Service Management System
      </footer>
    </div>
  );
}

