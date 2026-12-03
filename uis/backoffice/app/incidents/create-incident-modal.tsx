"use client";

/**
 * Create-incident modal for /incidents.
 *
 * Loaded on demand with next/dynamic from page.tsx: the screen is mostly used
 * to read and triage incidents, so the form's code is only downloaded when
 * someone clicks "Nueva incidencia". It owns its form state, so typing no
 * longer re-renders the incidents table and the metric cards behind it.
 */

import { useState, type FormEvent } from "react";
import { createIncident } from "@/lib/api";
import {
  INCIDENT_BRANCH_LABELS,
  INCIDENT_BRANCH_VALUES,
  INCIDENT_CATEGORY_LABELS,
  INCIDENT_CATEGORY_VALUES,
  INCIDENT_ORIGIN_LABELS,
  INCIDENT_ORIGIN_VALUES,
  type IncidentCreate,
} from "@/lib/types";
import { CloseIcon, Spinner } from "@/lib/components";
import { friendlyError } from "./incident-errors";

const emptyIncident: IncidentCreate = {
  title: "",
  description: "",
  category: "customer_support",
  origin: "customer",
  branch: "central",
};

type Props = {
  onClose: () => void;
  /** Called after a successful create; the parent closes the modal and refreshes. */
  onCreated: () => Promise<void> | void;
};

export default function CreateIncidentModal({ onClose, onCreated }: Props) {
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);
  const [newIncident, setNewIncident] = useState<IncidentCreate>(emptyIncident);

  const handleCreateSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!newIncident.title.trim() || !newIncident.description.trim()) {
      setCreateError("Completa el título y la descripción antes de registrar la incidencia.");
      return;
    }

    if (newIncident.origin === "branch" && !newIncident.branch) {
      setCreateError("La sede es obligatoria cuando la incidencia se reporta desde una sede.");
      return;
    }

    setCreating(true);
    setCreateError(null);
    try {
      await createIncident({
        ...newIncident,
        title: newIncident.title.trim(),
        description: newIncident.description.trim(),
      });
      await onCreated();
    } catch (err) {
      setCreateError(friendlyError(err, "No se pudo registrar la incidencia."));
    } finally {
      setCreating(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 overflow-y-auto">
      <div className="flex items-center justify-center min-h-screen px-4 pt-4 pb-20 text-center">
        <div className="fixed inset-0 bg-black/40 transition-opacity" onClick={onClose} />
        <div className="relative bg-white rounded-2xl shadow-xl max-w-2xl w-full p-6 sm:p-8 text-left">
          <div className="flex items-center justify-between mb-6">
            <h2 className="text-xl font-bold text-gray-900">Nueva incidencia</h2>
            <button onClick={onClose} className="text-gray-400 hover:text-gray-600 transition-colors" aria-label="Cerrar">
              <CloseIcon />
            </button>
          </div>

          <form onSubmit={handleCreateSubmit} className="space-y-4">
            <div>
              <label htmlFor="title" className="block text-sm font-medium text-gray-700 mb-1">Título <span className="text-red-500">*</span></label>
              <input id="title" required value={newIncident.title} onChange={(event) => setNewIncident((prev) => ({ ...prev, title: event.target.value }))} className="w-full rounded-lg border border-gray-300 px-4 py-2.5 text-sm focus:ring-2 focus:ring-indigo-200 focus:border-indigo-500 outline-none" placeholder="Ej. Cliente no puede acceder al portal" />
            </div>
            <div>
              <label htmlFor="description" className="block text-sm font-medium text-gray-700 mb-1">Descripción <span className="text-red-500">*</span></label>
              <textarea id="description" required rows={5} value={newIncident.description} onChange={(event) => setNewIncident((prev) => ({ ...prev, description: event.target.value }))} className="w-full rounded-lg border border-gray-300 px-4 py-2.5 text-sm focus:ring-2 focus:ring-indigo-200 focus:border-indigo-500 outline-none resize-y" placeholder="Describe qué ocurrió, a quién afecta y qué impacto tiene." />
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div>
                <label htmlFor="category" className="block text-sm font-medium text-gray-700 mb-1">Categoría</label>
                <select id="category" value={newIncident.category} onChange={(event) => setNewIncident((prev) => ({ ...prev, category: event.target.value as IncidentCreate["category"] }))} className="w-full rounded-lg border border-gray-300 px-3 py-2.5 text-sm bg-white focus:ring-2 focus:ring-indigo-200 focus:border-indigo-500 outline-none">
                  {INCIDENT_CATEGORY_VALUES.map((category) => <option key={category} value={category}>{INCIDENT_CATEGORY_LABELS[category]}</option>)}
                </select>
              </div>
              <div>
                <label htmlFor="origin" className="block text-sm font-medium text-gray-700 mb-1">Origen</label>
                <select id="origin" value={newIncident.origin} onChange={(event) => setNewIncident((prev) => ({ ...prev, origin: event.target.value as IncidentCreate["origin"] }))} className="w-full rounded-lg border border-gray-300 px-3 py-2.5 text-sm bg-white focus:ring-2 focus:ring-indigo-200 focus:border-indigo-500 outline-none">
                  {INCIDENT_ORIGIN_VALUES.map((origin) => <option key={origin} value={origin}>{INCIDENT_ORIGIN_LABELS[origin]}</option>)}
                </select>
              </div>
              <div>
                <label htmlFor="branch" className="block text-sm font-medium text-gray-700 mb-1">Sede <span className="text-red-500">*</span></label>
                <select
                  id="branch"
                  value={newIncident.branch}
                  onChange={(event) => setNewIncident((prev) => ({ ...prev, branch: event.target.value as IncidentCreate["branch"] }))}
                  className={`w-full rounded-lg border px-3 py-2.5 text-sm bg-white focus:ring-2 focus:border-indigo-500 outline-none ${newIncident.origin === "branch" ? "border-amber-400 bg-amber-50 ring-2 ring-amber-100" : "border-gray-300 focus:ring-indigo-200"}`}
                >
                  {INCIDENT_BRANCH_VALUES.map((branch) => <option key={branch} value={branch}>{INCIDENT_BRANCH_LABELS[branch]}</option>)}
                </select>
                {newIncident.origin === "branch" && (
                  <p className="mt-1 text-xs text-amber-700">La incidencia reportada desde una sede requiere asignar la sede responsable.</p>
                )}
              </div>
            </div>

            {createError && <div className="bg-red-50 border border-red-200 rounded-lg p-3"><p className="text-sm text-red-700">{createError}</p></div>}

            <div className="flex gap-3 pt-2">
              <button type="button" onClick={onClose} className="flex-1 px-4 py-2.5 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors">Cancelar</button>
              <button type="submit" disabled={creating} className="flex-1 px-4 py-2.5 text-sm font-semibold text-white bg-indigo-700 rounded-lg hover:bg-indigo-800 disabled:opacity-50 disabled:cursor-not-allowed transition-colors flex items-center justify-center gap-2">
                {creating && <Spinner className="w-4 h-4" />}
                {creating ? "Registrando..." : "Registrar incidencia"}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}
